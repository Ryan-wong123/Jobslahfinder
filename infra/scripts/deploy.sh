#!/usr/bin/env bash
# Deploy only CI-scanned image digests; preserve previous images for rollback.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")/../.."
: "${DEPLOY_SHA:?DEPLOY_SHA is required}"
[[ "$DEPLOY_SHA" =~ ^[0-9a-f]{40}$ ]] || exit 1
for name in BACKEND_IMAGE FRONTEND_IMAGE; do
  [[ "${!name:-}" =~ ^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ ]] || { echo "Scanned image digest missing: $name" >&2; exit 1; }
done
RELEASE_BACKEND_IMAGE="$BACKEND_IMAGE"
RELEASE_FRONTEND_IMAGE="$FRONTEND_IMAGE"
[ -f .env ] || { echo "Missing .env" >&2; exit 1; }
set -a; . ./.env; set +a
: "${DOMAIN:?DOMAIN is required}"
: "${MIGRATION_DATABASE_URL:?Run configure-env.sh before this release}"
# The maintenance service (own database role) was added after the first releases. An existing .env has no credentials
# for it, so create them once here; the values are random, stay in .env (mode 600) and are applied by the role script.
if [ -z "${MAINTENANCE_DB_PASSWORD:-}" ]; then
  MAINTENANCE_DB_PASSWORD="$(openssl rand -hex 32)"
  sed -i '/^MAINTENANCE_DB_PASSWORD=/d;/^MAINTENANCE_DATABASE_URL=/d' .env
  printf 'MAINTENANCE_DB_PASSWORD=%s\n' "$MAINTENANCE_DB_PASSWORD" >> .env
  MAINTENANCE_DATABASE_URL=""
fi
if [ -z "${MAINTENANCE_DATABASE_URL:-}" ]; then
  : "${POSTGRES_DB:?POSTGRES_DB is required}"
  MAINTENANCE_DATABASE_URL="postgresql+psycopg://jobapp_maintenance:${MAINTENANCE_DB_PASSWORD}@postgres:5432/${POSTGRES_DB}"
  sed -i '/^MAINTENANCE_DATABASE_URL=/d' .env
  printf 'MAINTENANCE_DATABASE_URL=%s\n' "$MAINTENANCE_DATABASE_URL" >> .env
fi
chmod 600 .env
export MAINTENANCE_DB_PASSWORD MAINTENANCE_DATABASE_URL
PREVIOUS_SHA="${PREVIOUS_SHA:-$(git rev-parse HEAD)}"
COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml"
# The named worker policy must be loaded before replacing any service.
sudo -n bash infra/scripts/install-sandbox-apparmor.sh --require
mkdir -p .releases
# A legacy release has a different Redis/worker/environment contract. Never
# pretend its images can roll back safely under the new security architecture.
if [ -f .release.env ] && grep -qx 'ROLE_CONTRACT=security-v1' .release.env; then
  cp .release.env .releases/previous.env
else
  : > .releases/previous.env
fi
export BACKEND_IMAGE="$RELEASE_BACKEND_IMAGE" FRONTEND_IMAGE="$RELEASE_FRONTEND_IMAGE"

# Image refs recorded in a release env file (BACKEND_IMAGE, FRONTEND_IMAGE), one per line. A release recorded before the
# scraper was retired may also list SCRAPER_IMAGE; it is ignored, so that image is no longer kept.
release_refs() {
  [ -s "$1" ] || return 0
  sed -n -E 's/^(BACKEND|FRONTEND)_IMAGE=(.+)$/\2/p' "$1"
}

# Keep only the release being deployed and the one it replaces (the rollback target); remove every other image that no
# container uses. `docker rmi` without -f refuses images that a container still uses, so a running service is never hurt.
prune_old_releases() {
  local keep_ids="" ref id
  for ref in "$RELEASE_BACKEND_IMAGE" "$RELEASE_FRONTEND_IMAGE" $(release_refs .releases/previous.env); do
    id="$(docker image inspect --format '{{.Id}}' "$ref" 2>/dev/null || true)"
    [ -z "$id" ] || keep_ids="$keep_ids $id"
  done
  docker image ls --no-trunc --format '{{.ID}}' | sort -u | while read -r id; do
    case " $keep_ids " in *" $id "*) continue ;; esac
    docker rmi "$id" >/dev/null 2>&1 || true
  done
  docker builder prune -af >/dev/null 2>&1 || true
}

# Free space in MB on the filesystem holding a path (the first existing parent is used).
free_mb() {
  local target="$1"
  while [ ! -e "$target" ] && [ "$target" != / ]; do target="$(dirname "$target")"; done
  df -Pk "$target" | awk 'NR==2 {print int($4 / 1024)}'
}

# A full disk crashes the SSM agent and leaves a half-finished release, so check before changing anything. If space is
# short, first drop images of older releases (never the running one or the rollback target), then re-check.
MIN_FREE_MB="${DEPLOY_MIN_FREE_MB:-4096}"
[[ "$MIN_FREE_MB" =~ ^[0-9]+$ ]] || { echo "DEPLOY_MIN_FREE_MB must be a whole number of MB" >&2; exit 1; }
DOCKER_ROOT="$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || true)"
DISK_PATHS="/ ${DOCKER_ROOT:-/var/lib/docker}"
disk_short() {
  local path free
  for path in $DISK_PATHS; do
    free="$(free_mb "$path")"
    if [ "${free:-0}" -lt "$MIN_FREE_MB" ]; then
      SHORT_PATH="$path"; SHORT_FREE="${free:-0}"
      return 0
    fi
  done
  return 1
}
if disk_short; then
  echo "Low disk space (${SHORT_FREE} MB free on ${SHORT_PATH}, need ${MIN_FREE_MB} MB); removing images of older releases." >&2
  prune_old_releases
fi
if disk_short; then
  echo "Deployment stopped before any change: not enough free disk space. ${SHORT_FREE} MB is free on ${SHORT_PATH} and at least ${MIN_FREE_MB} MB is needed to pull and start a release. The running release was not touched. Free space (docker system df, docker image ls, old files in /var/backups/jobapp), then re-run the deploy." >&2
  exit 1
fi

# Registry read credentials, if needed, are provisioned on the host separately.
$COMPOSE pull backend frontend postgres redis nginx
PREDEPLOY_BACKUP_TAKEN=0
if $COMPOSE ps --status running postgres 2>/dev/null | grep -q postgres; then
  sudo -n bash infra/scripts/backup-prod.sh "$BACKEND_IMAGE"
  PREDEPLOY_BACKUP_TAKEN=1
fi

smoke_test() {
  for attempt in $(seq 1 24); do
    if curl -fsS --max-time 5 "https://${DOMAIN}/api/ready" >/dev/null; then
      bash infra/scripts/verify-deploy.sh
      return $?
    fi
    sleep 5
  done
  return 1
}

# Why is the maintenance container unhealthy? Print its state and last log lines (never fatal). Secrets in connection
# strings are masked, and the Docker health log shows only what the health check printed.
maintenance_diagnostics() {
  local id
  echo "----- maintenance diagnostics -----"
  id="$($COMPOSE ps -aq maintenance 2>/dev/null | head -n1)" || true
  if [ -z "$id" ]; then echo "container not found"; echo "----- end maintenance diagnostics -----"; return 0; fi
  docker inspect --format 'status={{.State.Status}} exit={{.State.ExitCode}} oomkilled={{.State.OOMKilled}} restarts={{.RestartCount}} health={{if .State.Health}}{{.State.Health.Status}}{{end}} mem_limit={{.HostConfig.Memory}}' "$id" 2>&1 | head -n 3 || true
  echo "-- last health check results"
  docker inspect --format '{{if .State.Health}}{{range .State.Health.Log}}{{.ExitCode}}: {{.Output}}{{end}}{{end}}' "$id" 2>&1 | tail -n 12 | cut -c1-300 || true
  echo "-- last log lines"
  docker logs --tail 40 "$id" 2>&1 | sed -E 's#://[^@/ ]*@#://***@#g' | cut -c1-300 || true
  echo "----- end maintenance diagnostics -----"
}

deploy_release() {
  $COMPOSE up -d postgres redis || return 1
  # Only this disposable migration process receives administrator credentials.
  DATABASE_URL="$MIGRATION_DATABASE_URL" $COMPOSE run --rm -T --no-deps -e DATABASE_URL backend alembic upgrade head || return 1
  bash infra/scripts/provision-db-roles.sh || return 1
  # The user-facing services decide whether a release stands. The maintenance service (scheduled data jobs only) is
  # started afterwards and only warned about, so a fault there can never take the site down or force a rollback.
  $COMPOSE up -d --no-build --wait --wait-timeout 240 --remove-orphans postgres redis backend worker beat frontend nginx || return 1
  if ! $COMPOSE up -d --no-build --no-deps --wait --wait-timeout 180 maintenance; then
    echo "WARNING: the maintenance service is not healthy; scheduled reminders, nudges and retention are paused." >&2
    maintenance_diagnostics >&2
  fi
  if [ "$PREDEPLOY_BACKUP_TAKEN" = 0 ]; then
    sudo -n bash infra/scripts/backup-prod.sh "$BACKEND_IMAGE" || return 1
  fi
  smoke_test
}

persist_image_refs() {
  for key in BACKEND_IMAGE FRONTEND_IMAGE; do
    if grep -q "^$key=" .env; then
      sed -i "s|^$key=.*|$key=${!key}|" .env
    else
      printf '%s=%s\n' "$key" "${!key}" >> .env
    fi
  done
  # The scraper image is retired; drop its stale reference.
  sed -i '/^SCRAPER_IMAGE=/d' .env
  chmod 600 .env
}

if deploy_release; then
  printf 'ROLE_CONTRACT=security-v1\nBACKEND_IMAGE=%s\nFRONTEND_IMAGE=%s\n' "$BACKEND_IMAGE" "$FRONTEND_IMAGE" > .release.env
  cp .release.env ".releases/$DEPLOY_SHA.env"
  persist_image_refs
  # Reclaim disk: keep only this release and the one it replaced, and never an image a container uses.
  prune_old_releases
  echo "Deployment verified. Previous images retained for rollback."
  exit 0
fi

echo "Deployment failed. Additive migrations and current infrastructure configuration are retained." >&2
if [ -s .releases/previous.env ]; then
  set -a; . .releases/previous.env; set +a
  # A previous image cannot run the maintenance service, so it is never part of a rollback.
  $COMPOSE stop maintenance || true
  if $COMPOSE up -d --no-deps --no-build --pull never --wait --wait-timeout 240 backend worker beat frontend; then
    cp .releases/previous.env .release.env
    persist_image_refs
  else
    $COMPOSE stop backend worker maintenance beat || true
    echo "Compatible-image rollback failed; application writers stopped for recovery." >&2
  fi
else
  $COMPOSE stop backend worker maintenance beat || true
  echo "No compatible security-v1 release exists. Application writers stopped; restore the protected pre-upgrade backup/configuration or roll forward." >&2
fi
exit 1
