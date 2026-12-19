#!/usr/bin/env bash
# ONE-TIME setup of the data-pipeline database role on the production host through AWS Systems Manager (no SSH, no inbound port), with the same
# OIDC role and mechanism as ssm-deploy.sh and ssm-pipeline.sh. Decision D-07 in docs/DECISIONS.md; delete the workflow that calls this after use.
#
# On the server it: backs up .env, creates PIPELINE_DB_PASSWORD with openssl ON THE SERVER if it is missing or a placeholder (an existing real value is
# never changed), writes PIPELINE_DATABASE_URL, recreates only the postgres container so it receives the variable, runs infra/scripts/provision-db-roles.sh
# and checks that the jobapp_pipeline role can sign in. The password is never printed, never passed on a command line, and never leaves the host;
# all output goes through mask-logs.sh. Safe to run again: it changes nothing once the role works.
#
# Required env: INSTANCE_ID, DEPLOY_PATH, AWS_REGION
# Optional env: REMOTE_USER (default ubuntu), PROVISION_DRY_RUN=1 (print the remote script and stop; used by the tests)
set -Eeuo pipefail

: "${INSTANCE_ID:?INSTANCE_ID is required}"
: "${DEPLOY_PATH:?DEPLOY_PATH is required}"
: "${AWS_REGION:?AWS_REGION is required}"
REMOTE_USER="${REMOTE_USER:-ubuntu}"

[[ "$INSTANCE_ID" =~ ^i-[0-9a-f]{8,17}$ ]] || { echo "INSTANCE_ID looks invalid." >&2; exit 1; }
[[ "$DEPLOY_PATH" =~ ^/[A-Za-z0-9._/-]+$ ]] || { echo "DEPLOY_PATH must be a simple absolute path." >&2; exit 1; }
[[ "$AWS_REGION" =~ ^[a-z]{2}-[a-z]+-[0-9]$ ]] || { echo "AWS_REGION looks invalid." >&2; exit 1; }
[[ "$REMOTE_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || { echo "REMOTE_USER looks invalid." >&2; exit 1; }

REMOTE_SCRIPT=$(cat <<'REMOTE'
set -Eeuo pipefail
set +x
cd "__DEPLOY_PATH__"
[ -f .env ] || { echo "Missing .env on the server." >&2; exit 1; }
export COMPOSE_FILE="docker-compose.yml:docker-compose.prod.yml"

get_env() { grep -m1 "^$1=" .env | cut -d= -f2- || true; }
set_env() { if grep -q "^$1=" .env; then sed -i "s|^$1=.*|$1=$2|" .env; else printf '%s=%s\n' "$1" "$2" >> .env; fi; }
is_placeholder() { local v; v="$(get_env "$1")"; [ -z "$v" ] || [[ "$v" == *change-me* ]]; }

DB="$(get_env POSTGRES_DB)"
[ -n "$DB" ] || { echo "POSTGRES_DB is not set in .env." >&2; exit 1; }

changed=0
if is_placeholder PIPELINE_DB_PASSWORD; then
  backup=".env.bak-pipeline-$(date -u +%Y%m%dT%H%M%SZ)"
  cp .env "$backup" && chmod 600 "$backup"
  echo "Backed up .env to $backup"
  set_env PIPELINE_DB_PASSWORD "$(openssl rand -hex 32)"
  changed=1
  echo "Generated PIPELINE_DB_PASSWORD on the server."
else
  echo "PIPELINE_DB_PASSWORD is already set; keeping it."
fi
want_url="postgresql+psycopg://jobapp_pipeline:$(get_env PIPELINE_DB_PASSWORD)@postgres:5432/$DB"
if [ "$(get_env PIPELINE_DATABASE_URL)" != "$want_url" ]; then
  if [ "$changed" = 0 ]; then backup=".env.bak-pipeline-$(date -u +%Y%m%dT%H%M%SZ)"; cp .env "$backup" && chmod 600 "$backup"; echo "Backed up .env to $backup"; fi
  set_env PIPELINE_DATABASE_URL "$want_url"
  echo "Wrote PIPELINE_DATABASE_URL."
fi
chmod 600 .env

# Recreate only postgres, and only if it does not already hold the variable, so the role script can read it.
if docker compose exec -T postgres sh -c 'test -n "$PIPELINE_DB_PASSWORD"' 2>/dev/null; then
  echo "The postgres container already has the pipeline password."
else
  echo "Recreating the postgres container (data volume kept)."
  docker compose up -d --no-deps postgres
fi
for _ in $(seq 1 40); do
  if docker compose exec -T postgres sh -c 'pg_isready -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"'; then break; fi
  sleep 3
done
docker compose exec -T postgres sh -c 'pg_isready -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"' || { echo "postgres did not become ready." >&2; exit 1; }

bash infra/scripts/provision-db-roles.sh
echo "Roles provisioned."

# Prove the role can sign in (the password stays inside the container environment) and can write only its own schemas.
docker compose exec -T postgres sh -c 'PGPASSWORD="$PIPELINE_DB_PASSWORD" psql -X -q -h 127.0.0.1 -U jobapp_pipeline -d "$POSTGRES_DB" -Atc "select '"'"'pipeline role signs in: '"'"' || current_user"'
docker compose exec -T postgres sh -c 'PGPASSWORD="$PIPELINE_DB_PASSWORD" psql -X -q -h 127.0.0.1 -U jobapp_pipeline -d "$POSTGRES_DB" -Atc "select '"'"'can create in lake_raw: '"'"' || has_schema_privilege('"'"'jobapp_pipeline'"'"', '"'"'lake_raw'"'"', '"'"'CREATE'"'"') || '"'"', can read users table: '"'"' || has_table_privilege('"'"'jobapp_pipeline'"'"', '"'"'public.users'"'"', '"'"'SELECT'"'"')"'
echo "Done. Run the Refresh Labour-Market Data workflow next."
REMOTE
)
REMOTE_SCRIPT="${REMOTE_SCRIPT//__DEPLOY_PATH__/$DEPLOY_PATH}"

if [ "${PROVISION_DRY_RUN:-0}" = 1 ]; then printf '%s\n' "$REMOTE_SCRIPT"; exit 0; fi

B64="$(printf '%s\n' "$REMOTE_SCRIPT" | base64 -w0)"
PARAMS_FILE="$(mktemp)"
trap 'rm -f "$PARAMS_FILE"' EXIT
jq -n --arg b64 "$B64" --arg user "$REMOTE_USER" '{
  commands: [
    "set -eu",
    "trap '"'"'rm -f /tmp/jobslah-provision.sh'"'"' EXIT",
    ("echo " + $b64 + " | base64 -d > /tmp/jobslah-provision.sh"),
    "chmod 755 /tmp/jobslah-provision.sh",
    ("sudo -u " + $user + " -H bash -c " + ("set -o pipefail; bash /tmp/jobslah-provision.sh 2>&1 | bash " + "'"$DEPLOY_PATH"'" + "/infra/scripts/mask-logs.sh" | @sh))
  ],
  executionTimeout: ["600"]
}' > "$PARAMS_FILE"

COMMAND_ID="$(aws ssm send-command \
  --region "$AWS_REGION" \
  --instance-ids "$INSTANCE_ID" \
  --document-name "AWS-RunShellScript" \
  --comment "Provision pipeline database role (one time)" \
  --parameters "file://$PARAMS_FILE" \
  --query "Command.CommandId" --output text)"
echo "SSM command id: $COMMAND_ID"

status="Pending"
for _ in $(seq 1 200); do
  sleep 3
  status="$(aws ssm get-command-invocation --region "$AWS_REGION" --command-id "$COMMAND_ID" --instance-id "$INSTANCE_ID" \
    --query Status --output text 2>/dev/null || echo Pending)"
  case "$status" in Success|Failed|Cancelled|TimedOut|Cancelling) break ;; esac
done

echo "----- output -----"
aws ssm get-command-invocation --region "$AWS_REGION" --command-id "$COMMAND_ID" --instance-id "$INSTANCE_ID" \
  --query "StandardOutputContent" --output text || true
echo "----- errors -----"
aws ssm get-command-invocation --region "$AWS_REGION" --command-id "$COMMAND_ID" --instance-id "$INSTANCE_ID" \
  --query "StandardErrorContent" --output text || true
echo "Status: $status"
[ "$status" = "Success" ]
