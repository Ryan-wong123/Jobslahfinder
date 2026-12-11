#!/usr/bin/env bash
# Show recent container status and logs from the EC2 host through AWS Systems Manager (read-only; no SSH).
# Runs in GitHub Actions after aws-actions/configure-aws-credentials (OIDC). Same role and mechanism as ssm-deploy.sh.
#
# Required env: INSTANCE_ID, DEPLOY_PATH, AWS_REGION, LOG_SERVICE
# Optional env: LOG_LINES (default 100), LOG_ERRORS_ONLY (true/false), REMOTE_USER (default ubuntu),
#               LOGS_DRY_RUN=1 (print the remote script and stop; used by the tests)
set -Eeuo pipefail

: "${INSTANCE_ID:?INSTANCE_ID is required}"
: "${DEPLOY_PATH:?DEPLOY_PATH is required}"
: "${AWS_REGION:?AWS_REGION is required}"
: "${LOG_SERVICE:?LOG_SERVICE is required}"
LOG_LINES="${LOG_LINES:-100}"
LOG_ERRORS_ONLY="${LOG_ERRORS_ONLY:-false}"
REMOTE_USER="${REMOTE_USER:-ubuntu}"

# Everything interpolated into the remote script is validated against a strict allowlist.
case "$LOG_SERVICE" in backend|worker|maintenance|beat|frontend|nginx|redis|postgres) ;; *) echo "Unknown service." >&2; exit 1 ;; esac
case "$LOG_LINES" in 25|50|100|200|400) ;; *) echo "LOG_LINES must be 25, 50, 100, 200 or 400." >&2; exit 1 ;; esac
case "$LOG_ERRORS_ONLY" in true|false) ;; *) echo "LOG_ERRORS_ONLY must be true or false." >&2; exit 1 ;; esac
[[ "$INSTANCE_ID" =~ ^i-[0-9a-f]{8,17}$ ]] || { echo "INSTANCE_ID looks invalid." >&2; exit 1; }
[[ "$DEPLOY_PATH" =~ ^/[A-Za-z0-9._/-]+$ ]] || { echo "DEPLOY_PATH must be a simple absolute path." >&2; exit 1; }
[[ "$REMOTE_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || { echo "REMOTE_USER looks invalid." >&2; exit 1; }

FILTER="cat"
if [ "$LOG_ERRORS_ONLY" = true ]; then
  FILTER="grep -iE 'error|critical|traceback|exception|denied|failed|unhealthy|killed|refused|timeout' || true"
fi

REMOTE_SCRIPT=$(cat <<REMOTE
set -Eeuo pipefail
cd "$DEPLOY_PATH"
COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml"
echo "== containers =="
\$COMPOSE ps --format 'table {{.Service}}\t{{.Status}}' 2>&1 | bash infra/scripts/mask-logs.sh
echo
echo "== $LOG_SERVICE: last $LOG_LINES lines (errors only: $LOG_ERRORS_ONLY) =="
\$COMPOSE logs --no-color --tail $LOG_LINES $LOG_SERVICE 2>&1 | bash infra/scripts/mask-logs.sh | $FILTER
REMOTE
)

if [ "${LOGS_DRY_RUN:-0}" = 1 ]; then printf '%s\n' "$REMOTE_SCRIPT"; exit 0; fi

B64="$(printf '%s\n' "$REMOTE_SCRIPT" | base64 -w0)"
PARAMS_FILE="$(mktemp)"
trap 'rm -f "$PARAMS_FILE"' EXIT
jq -n --arg b64 "$B64" --arg user "$REMOTE_USER" '{
  commands: [
    "set -eu",
    "trap '"'"'rm -f /tmp/jobslah-logs.sh'"'"' EXIT",
    ("echo " + $b64 + " | base64 -d > /tmp/jobslah-logs.sh"),
    "chmod 755 /tmp/jobslah-logs.sh",
    ("sudo -u " + $user + " -H bash /tmp/jobslah-logs.sh </dev/null")
  ],
  executionTimeout: ["300"]
}' > "$PARAMS_FILE"

COMMAND_ID="$(aws ssm send-command \
  --region "$AWS_REGION" \
  --instance-ids "$INSTANCE_ID" \
  --document-name "AWS-RunShellScript" \
  --comment "Show $LOG_SERVICE logs" \
  --parameters "file://$PARAMS_FILE" \
  --query "Command.CommandId" --output text)"
echo "SSM command id: $COMMAND_ID"

status="Pending"
for _ in $(seq 1 40); do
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
  --query "StandardErrorContent" --output text | bash "$(dirname "$0")/mask-logs.sh" || true
[ "$status" = "Success" ] || { echo "Log command did not succeed (status: $status)." >&2; exit 1; }
