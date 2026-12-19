#!/usr/bin/env python3
"""Tests for infra/scripts/ssm-provision-pipeline.sh: input validation, no secret in the generated script, and the remote script's behaviour run
against a throw-away directory with stub docker and openssl commands (no AWS or Docker needed)."""
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "infra" / "scripts" / "ssm-provision-pipeline.sh"
BASE = {"INSTANCE_ID": "i-0123456789abcdef0", "DEPLOY_PATH": "/opt/jobslahfinder", "AWS_REGION": "ap-southeast-1", "PROVISION_DRY_RUN": "1"}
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
check("dry run prints the remote script", ok.returncode == 0 and "provision-db-roles.sh" in ok.stdout, ok.stderr)
check("only postgres is recreated, never the other services", "up -d --no-deps postgres" in ok.stdout and not re.search(r"up -d[^\n]*(backend|frontend|nginx|worker)", ok.stdout))
check("the password is never echoed or put on a command line", not re.search(r'echo[^\n]*(\$PW|get_env PIPELINE_DB_PASSWORD|\$\{?PIPELINE_DB_PASSWORD)', ok.stdout) and "set +x" in ok.stdout)
check("an existing real password is kept", "already set; keeping it" in ok.stdout)
for name, kwargs in {
    "a bad instance id": {"INSTANCE_ID": "i-nope"}, "a relative deploy path": {"DEPLOY_PATH": "opt/x"}, "a deploy path with a shell character": {"DEPLOY_PATH": "/opt/x;id"},
    "a bad region": {"AWS_REGION": "mars"}, "a bad remote user": {"REMOTE_USER": "root;id"}, "a missing region": {"AWS_REGION": None},
}.items():
    check(f"refuses {name}", run(**kwargs).returncode != 0)

script_text = SCRIPT.read_text()
check("the temporary script is readable by the remote user (mode 755) and removed afterwards", "chmod 755 /tmp/jobslah-provision.sh" in script_text and "rm -f /tmp/jobslah-provision.sh" in script_text)

# --- behaviour of the remote script against stubs ---
with tempfile.TemporaryDirectory() as tmp:
    deploy = Path(tmp) / "deploy"
    (deploy / "infra" / "scripts").mkdir(parents=True)
    (deploy / "infra" / "scripts" / "provision-db-roles.sh").write_text("#!/usr/bin/env bash\necho provision-called >> \"$STUB_LOG\"\n")
    bindir = Path(tmp) / "bin"
    bindir.mkdir()
    # stub docker: logs the call; reports the pipeline password as present in the container only after a recreate
    (bindir / "docker").write_text(
        "#!/usr/bin/env bash\n"
        'echo "docker $*" >> "$STUB_LOG"\n'
        'case "$*" in\n'
        '  *"test -n"*) [ -f "$STUB_STATE" ] && exit 0 || exit 1;;\n'
        '  *"up -d --no-deps postgres"*) touch "$STUB_STATE"; exit 0;;\n'
        '  *"pg_isready"*) exit 0;;\n'
        '  *"psql"*) echo "stub psql ok"; exit 0;;\n'
        "esac\nexit 0\n")
    secret = "ab12" * 16  # a fake 64-character value, not a real secret
    (bindir / "openssl").write_text(f'#!/usr/bin/env bash\necho "{secret}"\n')
    for f in bindir.iterdir():
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
    (deploy / ".env").write_text("POSTGRES_DB=jobapp\nPIPELINE_DB_PASSWORD=change-me\nPIPELINE_DATABASE_URL=postgresql+psycopg://jobapp_pipeline:change-me@postgres:5432/jobapp\nAPP_DB_PASSWORD=keep-this-value\n")
    log, state = Path(tmp) / "log", Path(tmp) / "state"
    remote = run(DEPLOY_PATH=str(deploy)).stdout
    script = Path(tmp) / "remote.sh"
    script.write_text(remote)
    env = {"PATH": f"{bindir}:{os.environ['PATH']}", "STUB_LOG": str(log), "STUB_STATE": str(state)}

    def go():
        return subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True)

    first = go()
    envtext = (deploy / ".env").read_text()
    check("first run succeeds", first.returncode == 0, first.stdout + first.stderr)
    check("the password was generated into .env and the URL derived from it", f"PIPELINE_DB_PASSWORD={secret}" in envtext and f"jobapp_pipeline:{secret}@postgres:5432/jobapp" in envtext, envtext)
    check("other settings are untouched", "APP_DB_PASSWORD=keep-this-value" in envtext and "POSTGRES_DB=jobapp" in envtext)
    check("the secret never appears in the output", secret not in first.stdout + first.stderr, "secret leaked")
    check(".env stays private and one backup was made", stat.S_IMODE((deploy / ".env").stat().st_mode) & 0o077 == 0 and len(list(deploy.glob(".env.bak-pipeline-*"))) == 1)
    calls = log.read_text()
    check("postgres was recreated once, then the roles were provisioned", calls.count("up -d --no-deps postgres") == 1 and "provision-called" in calls, calls)
    log.write_text("")
    second = go()
    check("a second run succeeds and changes nothing", second.returncode == 0 and (deploy / ".env").read_text() == envtext, second.stdout + second.stderr)
    check("the second run makes no backup and does not recreate postgres", len(list(deploy.glob(".env.bak-pipeline-*"))) == 1 and "up -d --no-deps postgres" not in log.read_text())
    (deploy / ".env").write_text("PIPELINE_DB_PASSWORD=abc\n")
    check("it refuses when POSTGRES_DB is missing", go().returncode != 0)

workflow = (ROOT / ".github" / "workflows" / "provision-pipeline-role.yml").read_text()
check("the workflow is manual, main-only, confirmed, in the production environment, with OIDC", "workflow_dispatch" in workflow and "refs/heads/main" in workflow and "inputs.confirm == 'provision'" in workflow and "environment: production" in workflow and "id-token: write" in workflow and "push:" not in workflow and "schedule" not in workflow)
check("the workflow keeps no long-lived keys", "AWS_SECRET_ACCESS_KEY" not in workflow and "AWS_ACCESS_KEY_ID" not in workflow)

if failures:
    print("\n" + "\n".join(failures), file=sys.stderr)
    sys.exit(1)
print("\nAll checks passed")
