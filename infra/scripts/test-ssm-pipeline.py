#!/usr/bin/env python3
"""Tests for infra/scripts/ssm-pipeline.sh and run-pipeline.sh (dry run only; no AWS or Docker needed)."""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "infra" / "scripts" / "ssm-pipeline.sh"
BASE = {"INSTANCE_ID": "i-0123456789abcdef0", "DEPLOY_PATH": "/opt/jobslahfinder", "AWS_REGION": "ap-southeast-1", "PIPELINE_DRY_RUN": "1"}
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
check("dry run prints the memory-checked batch command", ok.returncode == 0 and "bash infra/scripts/run-pipeline.sh" in ok.stdout and "mask-logs.sh" in ok.stdout, ok.stderr)
check("no source and no force by default", "--source" not in ok.stdout and "--force" not in ok.stdout)
one = run(PIPELINE_SOURCE="mom_reentry_6m_quarterly_overall", PIPELINE_FORCE="true")
check("a source key and force are passed through", "--source mom_reentry_6m_quarterly_overall --force" in one.stdout, one.stdout)
for name, bad in [("shell metacharacters in the source", "x; rm -rf /"), ("upper case source", "BAD"), ("path-like source", "../etc"), ("backticks", "`id`"), ("space", "a b")]:
    r = run(PIPELINE_SOURCE=bad)
    check(f"refuses {name}", r.returncode != 0 and "rm -rf" not in r.stdout, r.stdout)
check("the memory guard defaults to 512 MB and is exported to the batch", 'export PIPELINE_MIN_FREE_MB="512"' in ok.stdout, ok.stdout)
check("the memory guard can be raised", 'export PIPELINE_MIN_FREE_MB="1024"' in run(PIPELINE_MIN_FREE_MB="1024").stdout)
for bad_guard in ("255", "4097", "50", "abc", "512; id", "0x200"):
    check(f"refuses a memory guard of {bad_guard!r}", run(PIPELINE_MIN_FREE_MB=bad_guard).returncode != 0)
prod = (ROOT / "docker-compose.prod.yml").read_text()
block = re.search(r"\n  pipeline:\n((?:    .*\n|\n)+)", prod)
check("the production compose file puts the pipeline on the data and outbound networks (found by the first live run)", bool(block) and "networks: !override [data, outbound]" in block.group(1), "pipeline is missing from docker-compose.prod.yml")
check("refuses a bad force value", run(PIPELINE_FORCE="yes; id").returncode != 0)
check("refuses a bad instance id", run(INSTANCE_ID="i-nope").returncode != 0)
check("refuses a relative deploy path", run(DEPLOY_PATH="opt/x").returncode != 0)
check("refuses a deploy path with a shell character", run(DEPLOY_PATH="/opt/x;id").returncode != 0)
check("requires AWS_REGION", run(AWS_REGION=None).returncode != 0)

text = (ROOT / "infra" / "scripts" / "run-pipeline.sh").read_text()
check("run-pipeline refuses to start below the memory floor", "MemAvailable" in text and "exit 3" in text and "1024" in text)
check("run-pipeline uses the pipeline profile only", "--profile pipeline run --rm pipeline run" in text)
workflow = (ROOT / ".github" / "workflows" / "data-refresh.yml").read_text()
check("the workflow runs only on main, in the production environment, with OIDC", "refs/heads/main" in workflow and "environment: production" in workflow and "id-token: write" in workflow)
check("the workflow keeps no long-lived keys", "AWS_ACCESS_KEY" not in workflow and "aws-actions/configure-aws-credentials" in workflow)

if failures:
    print("\n".join(failures), file=sys.stderr)
    sys.exit(1)
