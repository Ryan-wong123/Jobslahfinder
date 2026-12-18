#!/usr/bin/env bash
# Run the offline data pipeline once (spec FR-062, SC-102, SC-111). Operator or scheduled workflow only.
# Refuses to start when the host has less than MIN_FREE_MB of available memory, so a refresh can never push the site below the
# 1 GB of headroom it needs. Extra arguments are passed to the pipeline (for example: --source KEY, --force).
set -Eeuo pipefail
MIN_FREE_MB="${PIPELINE_MIN_FREE_MB:-1024}"
available_kb="$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)"
available_mb=$(( available_kb / 1024 ))
if [ "$available_mb" -lt "$MIN_FREE_MB" ]; then
  echo "Refusing to run: ${available_mb} MB available, at least ${MIN_FREE_MB} MB must stay free." >&2
  exit 3
fi
echo "Memory check passed: ${available_mb} MB available (minimum ${MIN_FREE_MB} MB)."
GIT_SHA="${GIT_SHA:-$(git rev-parse HEAD 2>/dev/null || true)}" docker compose --profile pipeline run --rm pipeline run "$@"
