#!/usr/bin/env python3
"""Tests for infra/scripts/ssm-memory.sh and its workflow: input validation and that the report is read-only (dry run only; no AWS or Docker needed)."""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "infra" / "scripts" / "ssm-memory.sh"
BASE = {"INSTANCE_ID": "i-0123456789abcdef0", "DEPLOY_PATH": "/opt/jobslahfinder", "AWS_REGION": "ap-southeast-1", "MEMORY_DRY_RUN": "1"}
failures = []


def run(**extra):
    env = {"PATH": os.environ["PATH"], **BASE, **extra}
    env = {k: v for k, v in env.items() if v is not None}
    return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name)
    if not condition:
        failures.append(f"{name}: {detail}")


ok = run()
check("dry run prints the report", ok.returncode == 0 and "free -m" in ok.stdout and "docker stats --no-stream" in ok.stdout, ok.stderr)
body = ok.stdout
check("the report only reads: no compose up, down, restart, stop, rm, run or exec of anything but psql show", not re.search(r"docker compose (up|down|restart|stop|rm|run|kill)|docker (rm|stop|kill|restart|run|exec)\b", body) and body.count("compose exec") == 1 and "show shared_buffers" in body)
check("it writes and deletes nothing on the host", not re.search(r"\brm\b|sed -i|>>|\btee\b|sysctl -w|swapon /|fallocate|mkswap", body), body)
check("output goes through the log mask", "mask-logs.sh" in body)
check("process names only, not command lines", "ps -eo rss=,comm=" in body and "args" not in body.split("top processes")[1].split("==")[0])
for name, kwargs in {"a bad instance id": {"INSTANCE_ID": "i-nope"}, "a relative deploy path": {"DEPLOY_PATH": "opt/x"}, "a deploy path with a shell character": {"DEPLOY_PATH": "/opt/x;id"},
                     "a bad region": {"AWS_REGION": "mars"}, "a bad remote user": {"REMOTE_USER": "root;id"}, "a missing region": {"AWS_REGION": None}}.items():
    check(f"refuses {name}", run(**kwargs).returncode != 0)
workflow = (ROOT / ".github" / "workflows" / "host-memory-report.yml").read_text()
check("the workflow is manual, main-only, in the production environment, with OIDC and no long-lived keys",
      "workflow_dispatch" in workflow and "refs/heads/main" in workflow and "environment: production" in workflow and "id-token: write" in workflow
      and "push:" not in workflow and "schedule" not in workflow and "AWS_SECRET_ACCESS_KEY" not in workflow and "AWS_ACCESS_KEY_ID" not in workflow)

if failures:
    print("\n" + "\n".join(failures), file=sys.stderr)
    sys.exit(1)
print("\nAll checks passed")
