#!/usr/bin/env bash
# ONE-TIME trim of idle host services on the production EC2 host through AWS Systems Manager (no SSH, no inbound port), same OIDC role and
# mechanism as the other ssm-* scripts. Decision D-10 in docs/DECISIONS.md. It stops and disables services that a small EBS-backed cloud VM does not use,
# to free memory: multipathd (multipath storage), ModemManager (cellular modems), udisks2 (desktop disk management), fwupd (firmware updates).
# It prints memory before and after. It touches nothing the site, Docker, SSH, Systems Manager, networking or time sync depend on, only services that
# exist, and it is idempotent. Undo: `sudo systemctl enable --now <unit>`.
#
# Required env: INSTANCE_ID, AWS_REGION
# Optional env: REMOTE_USER (default ubuntu), TRIM_DRY_RUN=1 (print the remote script and stop; used by the tests)
set -Eeuo pipefail

: "${INSTANCE_ID:?INSTANCE_ID is required}"
: "${AWS_REGION:?AWS_REGION is required}"
REMOTE_USER="${REMOTE_USER:-ubuntu}"

[[ "$INSTANCE_ID" =~ ^i-[0-9a-f]{8,17}$ ]] || { echo "INSTANCE_ID looks invalid." >&2; exit 1; }
[[ "$AWS_REGION" =~ ^[a-z]{2}-[a-z]+-[0-9]$ ]] || { echo "AWS_REGION looks invalid." >&2; exit 1; }
[[ "$REMOTE_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || { echo "REMOTE_USER looks invalid." >&2; exit 1; }

REMOTE_SCRIPT=$(cat <<'REMOTE'
set -uo pipefail
UNITS="multipathd.service multipathd.socket ModemManager.service udisks2.service fwupd.service fwupd-refresh.timer fwupd-refresh.service"
echo "== before =="; free -m | sed -n '1,2p'
for u in $UNITS; do
  if systemctl list-unit-files "$u" --no-legend 2>/dev/null | grep -q "^$u"; then
    state="$(systemctl is-active "$u" 2>/dev/null || true)"
    sudo systemctl disable --now "$u" >/dev/null 2>&1 || true
    sudo systemctl mask "$u" >/dev/null 2>&1 || true
    echo "$u: was $state, now $(systemctl is-active "$u" 2>/dev/null || true) (disabled and masked)"
  else
    echo "$u: not installed"
  fi
done
sleep 3
echo; echo "== after =="; free -m | sed -n '1,2p'
echo; echo "== still running (must include docker, ssh, amazon-ssm-agent, chrony) =="
systemctl is-active docker ssh chrony snap.amazon-ssm-agent.amazon-ssm-agent.service 2>&1
REMOTE
)

if [ "${TRIM_DRY_RUN:-0}" = 1 ]; then printf '%s\n' "$REMOTE_SCRIPT"; exit 0; fi

B64="$(printf '%s\n' "$REMOTE_SCRIPT" | base64 -w0)"
PARAMS_FILE="$(mktemp)"
trap 'rm -f "$PARAMS_FILE"' EXIT
jq -n --arg b64 "$B64" --arg user "$REMOTE_USER" '{
  commands: [
    "set -eu",
    "trap '"'"'rm -f /tmp/jobslah-trim.sh'"'"' EXIT",
    ("echo " + $b64 + " | base64 -d > /tmp/jobslah-trim.sh"),
    "chmod 755 /tmp/jobslah-trim.sh",
    ("sudo -u " + $user + " -H bash /tmp/jobslah-trim.sh </dev/null")
  ],
  executionTimeout: ["300"]
}' > "$PARAMS_FILE"

COMMAND_ID="$(aws ssm send-command \
  --region "$AWS_REGION" \
  --instance-ids "$INSTANCE_ID" \
  --document-name "AWS-RunShellScript" \
  --comment "Trim idle host services (one time)" \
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
