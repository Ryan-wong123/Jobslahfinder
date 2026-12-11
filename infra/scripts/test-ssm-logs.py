"""Check the read-only log script: strict input allowlist, fixed remote command, and masking. No AWS access needed."""
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
BASE = {"INSTANCE_ID": "i-0123456789abcdef0", "DEPLOY_PATH": "/home/ubuntu/app", "AWS_REGION": "ap-southeast-1",
        "LOGS_DRY_RUN": "1", "PATH": os.environ["PATH"]}


def run(**overrides):
    env = {**BASE, "LOG_SERVICE": "maintenance", **overrides}
    return subprocess.run(["bash", str(ROOT / "infra/scripts/ssm-logs.sh")], env=env, capture_output=True, text=True)


def main():
    ok = run()
    assert ok.returncode == 0, ok.stderr
    assert "logs --no-color --tail 100 maintenance" in ok.stdout and "mask-logs.sh" in ok.stdout
    assert "grep" not in ok.stdout  # not filtered unless asked
    filtered = run(LOG_ERRORS_ONLY="true", LOG_LINES="400", LOG_SERVICE="backend")
    assert filtered.returncode == 0 and "grep -iE" in filtered.stdout and "--tail 400 backend" in filtered.stdout
    for name in ("backend", "worker", "maintenance", "beat", "frontend", "nginx", "redis", "postgres"):
        assert run(LOG_SERVICE=name).returncode == 0, name
    bad_inputs = [
        {"LOG_SERVICE": "maintenance; rm -rf /"}, {"LOG_SERVICE": "../etc"}, {"LOG_SERVICE": "certbot"}, {"LOG_SERVICE": ""},
        {"LOG_LINES": "100; id"}, {"LOG_LINES": "9999"}, {"LOG_LINES": "-1"}, {"LOG_ERRORS_ONLY": "yes"},
        {"INSTANCE_ID": "i-123"}, {"DEPLOY_PATH": "/app; id"}, {"DEPLOY_PATH": "relative"}, {"REMOTE_USER": "root;id"},
    ]
    for overrides in bad_inputs:
        result = run(**overrides)
        assert result.returncode == 1 and "echo" not in result.stdout and result.stdout == "", (overrides, result.stdout, result.stderr)
    sample = ("redis://broker:s3cret@redis:6379/0 user bob@example.com Authorization: Bearer abcdefgh12345678 "
              "password=hunter2 key=" + "0123456789abcdef" * 3 + " Cookie: sid=abc123; plain line")
    masked = subprocess.run(["bash", str(ROOT / "infra/scripts/mask-logs.sh")], input=sample, capture_output=True, text=True).stdout
    for secret in ("s3cret", "bob@example.com", "abcdefgh12345678", "hunter2", "0123456789abcdef0123", "abc123"):
        assert secret not in masked, (secret, masked)
    assert "plain line" in masked
    long_line = subprocess.run(["bash", str(ROOT / "infra/scripts/mask-logs.sh")], input="x" * 1000, capture_output=True, text=True).stdout
    assert len(long_line.strip()) == 400
    print("PASS ssm logs: input allowlist, fixed command, masking")


if __name__ == "__main__":
    main()
