#!/usr/bin/env python3
"""Tests for infra/scripts/ssm-trim-host.sh and its workflow: validation, that only the intended idle services are touched, and that the workflow is gated."""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "infra" / "scripts" / "ssm-trim-host.sh"
BASE = {"INSTANCE_ID": "i-0123456789abcdef0", "AWS_REGION": "ap-southeast-1", "TRIM_DRY_RUN": "1"}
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
body = ok.stdout
check("dry run prints the remote script", ok.returncode == 0 and "disable --now" in body, ok.stderr)
units = set(re.search(r'UNITS="([^"]+)"', body).group(1).split()) if re.search(r'UNITS="([^"]+)"', body) else set()
check("only the intended idle services are listed", units == {"multipathd.service", "multipathd.socket", "ModemManager.service", "udisks2.service", "fwupd.service", "fwupd-refresh.timer", "fwupd-refresh.service"}, str(units))
check("nothing the host needs is touched (docker, ssh, ssm agent, networking, time sync, containerd, journald)", not re.search(r"docker|containerd|\bssh\b|ssm|chrony|networkd|resolved|journald|cron|rsyslog", re.search(r'UNITS="([^"]+)"', body).group(1)))
check("it only disables and masks units, with no deletion or package removal", not re.search(r"\brm\b|apt|dpkg|snap remove|systemctl (stop|kill) (docker|ssh)|reboot|shutdown", body), body)
check("it reports memory before and after and that the essential services still run", "== before ==" in body and "== after ==" in body and "systemctl is-active docker ssh chrony" in body)
for name, kwargs in {"a bad instance id": {"INSTANCE_ID": "i-nope"}, "a bad region": {"AWS_REGION": "mars"}, "a bad remote user": {"REMOTE_USER": "root;id"}, "a missing region": {"AWS_REGION": None}}.items():
    check(f"refuses {name}", run(**kwargs).returncode != 0)
workflow = (ROOT / ".github" / "workflows" / "trim-host-services.yml").read_text()
check("the workflow is manual, confirmed, main-only, in the production environment, with OIDC and no long-lived keys",
      "workflow_dispatch" in workflow and "inputs.confirm == 'trim'" in workflow and "refs/heads/main" in workflow and "environment: production" in workflow
      and "id-token: write" in workflow and "push:" not in workflow and "schedule" not in workflow and "AWS_SECRET_ACCESS_KEY" not in workflow)

if failures:
    print("\n" + "\n".join(failures), file=sys.stderr)
    sys.exit(1)
print("\nAll checks passed")
