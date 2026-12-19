#!/usr/bin/env bash
# Read-only memory report for the EC2 host through AWS Systems Manager (no SSH, no inbound port). Runs in GitHub Actions after
# aws-actions/configure-aws-credentials (OIDC), same role and mechanism as ssm-logs.sh. It changes nothing on the server: it prints
# `free`, swap, container memory against its limit, the biggest processes (names only), host services, recent out-of-memory kills and a few
# database settings, all through mask-logs.sh.
#
# Required env: INSTANCE_ID, DEPLOY_PATH, AWS_REGION
# Optional env: REMOTE_USER (default ubuntu), MEMORY_DRY_RUN=1 (print the remote script and stop; used by the tests)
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
set -uo pipefail
cd "__DEPLOY_PATH__"
export COMPOSE_FILE="docker-compose.yml:docker-compose.prod.yml"
{
echo "== host memory (free -m) =="; free -m
echo; echo "== /proc/meminfo (selected, kB) =="
grep -E '^(MemTotal|MemFree|MemAvailable|Buffers|Cached|SwapTotal|SwapFree|Shmem|Slab|SReclaimable):' /proc/meminfo
echo; echo "== swap =="; swapon --show 2>&1 || true; echo "swappiness=$(cat /proc/sys/vm/swappiness)"
echo; echo "== containers: usage against limit =="
docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.CPUPerc}}\t{{.PIDs}}' 2>&1
echo; echo "== top processes by resident memory (MB, name only) =="
ps -eo rss=,comm= --sort=-rss | head -15 | awk '{printf "%7.1f MB  %s\n", $1/1024, $2}'
echo; echo "== memory held by container (sum of process RSS, MB) =="
for c in $(docker ps --format '{{.Names}}'); do
  pids="$(docker top "$c" -eo rss 2>/dev/null | tail -n +2 | awk '{s+=$1} END {printf "%.0f", s/1024}')"
  echo "$c ${pids:-0} MB"
done
echo; echo "== host services running (names) =="
systemctl list-units --type=service --state=running --no-legend 2>/dev/null | awk '{print $1}' | head -40
echo; echo "== out-of-memory kills, last 14 days =="
(journalctl -k --since "14 days ago" 2>/dev/null | grep -iE 'out of memory|oom-kill|killed process' | tail -8) || true
echo "(none above means none recorded)"
echo; echo "== database memory settings =="
docker compose exec -T postgres sh -c 'psql -X -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "show shared_buffers; show max_connections; show work_mem; show effective_cache_size; show maintenance_work_mem"' 2>&1
echo; echo "== compose memory limits (MB) =="
docker compose config 2>/dev/null | awk '/^  [a-z]+:$/ {svc=$1} /memory:|mem_limit:/ {print svc, $0}' | head -20
} 2>&1 | bash infra/scripts/mask-logs.sh
REMOTE
)
REMOTE_SCRIPT="${REMOTE_SCRIPT//__DEPLOY_PATH__/$DEPLOY_PATH}"

if [ "${MEMORY_DRY_RUN:-0}" = 1 ]; then printf '%s\n' "$REMOTE_SCRIPT"; exit 0; fi

B64="$(printf '%s\n' "$REMOTE_SCRIPT" | base64 -w0)"
PARAMS_FILE="$(mktemp)"
trap 'rm -f "$PARAMS_FILE"' EXIT
jq -n --arg b64 "$B64" --arg user "$REMOTE_USER" '{
  commands: [
    "set -eu",
    "trap '"'"'rm -f /tmp/jobslah-memory.sh'"'"' EXIT",
    ("echo " + $b64 + " | base64 -d > /tmp/jobslah-memory.sh"),
    "chmod 755 /tmp/jobslah-memory.sh",
    ("sudo -u " + $user + " -H bash /tmp/jobslah-memory.sh </dev/null")
  ],
  executionTimeout: ["300"]
}' > "$PARAMS_FILE"

COMMAND_ID="$(aws ssm send-command \
  --region "$AWS_REGION" \
  --instance-ids "$INSTANCE_ID" \
  --document-name "AWS-RunShellScript" \
  --comment "Read-only memory report" \
  --parameters "file://$PARAMS_FILE" \
  --query "Command.CommandId" --output text)"
echo "SSM command id: $COMMAND_ID"

status="Pending"
for _ in $(seq 1 100); do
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
