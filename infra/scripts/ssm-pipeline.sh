#!/usr/bin/env bash
# Run the offline data pipeline on the EC2 host through AWS Systems Manager (no SSH, no inbound port). Runs in GitHub Actions after
# aws-actions/configure-aws-credentials (OIDC), with the same role and mechanism as ssm-deploy.sh and ssm-logs.sh. The pipeline is a
# batch container started on demand (infra/scripts/run-pipeline.sh checks free memory first); nothing stays running afterwards.
#
# Required env: INSTANCE_ID, DEPLOY_PATH, AWS_REGION
# Optional env: PIPELINE_SOURCE (one verified source key), PIPELINE_FORCE (true/false), PIPELINE_MIN_FREE_MB (memory that must stay free,
#               256 to 4096, default 512; decision D-06), REMOTE_USER (default ubuntu),
#               PIPELINE_DRY_RUN=1 (print the remote script and stop; used by the tests)
set -Eeuo pipefail

: "${INSTANCE_ID:?INSTANCE_ID is required}"
: "${DEPLOY_PATH:?DEPLOY_PATH is required}"
: "${AWS_REGION:?AWS_REGION is required}"
PIPELINE_SOURCE="${PIPELINE_SOURCE:-}"
PIPELINE_FORCE="${PIPELINE_FORCE:-false}"
PIPELINE_MIN_FREE_MB="${PIPELINE_MIN_FREE_MB:-512}"
REMOTE_USER="${REMOTE_USER:-ubuntu}"

# Everything interpolated into the remote script is validated against a strict allowlist.
[[ "$INSTANCE_ID" =~ ^i-[0-9a-f]{8,17}$ ]] || { echo "INSTANCE_ID looks invalid." >&2; exit 1; }
[[ "$DEPLOY_PATH" =~ ^/[A-Za-z0-9._/-]+$ ]] || { echo "DEPLOY_PATH must be a simple absolute path." >&2; exit 1; }
[[ "$REMOTE_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || { echo "REMOTE_USER looks invalid." >&2; exit 1; }
[[ -z "$PIPELINE_SOURCE" || "$PIPELINE_SOURCE" =~ ^[a-z][a-z0-9_]{2,79}$ ]] || { echo "PIPELINE_SOURCE must be a source key." >&2; exit 1; }
[[ "$PIPELINE_MIN_FREE_MB" =~ ^[0-9]{3,4}$ && "$PIPELINE_MIN_FREE_MB" -ge 256 && "$PIPELINE_MIN_FREE_MB" -le 4096 ]] || { echo "PIPELINE_MIN_FREE_MB must be a whole number from 256 to 4096." >&2; exit 1; }
case "$PIPELINE_FORCE" in true|false) ;; *) echo "PIPELINE_FORCE must be true or false." >&2; exit 1 ;; esac

ARGS=""
if [ -n "$PIPELINE_SOURCE" ]; then ARGS="$ARGS --source $PIPELINE_SOURCE"; fi
if [ "$PIPELINE_FORCE" = true ]; then ARGS="$ARGS --force"; fi

REMOTE_SCRIPT=$(cat <<REMOTE
set -Eeuo pipefail
cd "$DEPLOY_PATH"
export COMPOSE_FILE="docker-compose.yml:docker-compose.prod.yml"
export PIPELINE_MIN_FREE_MB="$PIPELINE_MIN_FREE_MB"
bash infra/scripts/run-pipeline.sh$ARGS 2>&1 | bash infra/scripts/mask-logs.sh
REMOTE
)

if [ "${PIPELINE_DRY_RUN:-0}" = 1 ]; then printf '%s\n' "$REMOTE_SCRIPT"; exit 0; fi

B64="$(printf '%s\n' "$REMOTE_SCRIPT" | base64 -w0)"
PARAMS_FILE="$(mktemp)"
trap 'rm -f "$PARAMS_FILE"' EXIT
jq -n --arg b64 "$B64" --arg user "$REMOTE_USER" '{
  commands: [
    "set -eu",
    "trap '"'"'rm -f /tmp/jobslah-pipeline.sh'"'"' EXIT",
    ("echo " + $b64 + " | base64 -d > /tmp/jobslah-pipeline.sh"),
    "chmod 755 /tmp/jobslah-pipeline.sh",
    ("sudo -u " + $user + " -H bash /tmp/jobslah-pipeline.sh </dev/null")
  ],
  executionTimeout: ["900"]
}' > "$PARAMS_FILE"

COMMAND_ID="$(aws ssm send-command \
  --region "$AWS_REGION" \
  --instance-ids "$INSTANCE_ID" \
  --document-name "AWS-RunShellScript" \
  --comment "Run data pipeline" \
  --parameters "file://$PARAMS_FILE" \
  --query "Command.CommandId" --output text)"
echo "SSM command id: $COMMAND_ID"

status="Pending"
for _ in $(seq 1 300); do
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
