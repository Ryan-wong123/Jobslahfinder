"""Exercise release/rollback decisions with fake commands and no infrastructure access."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
IMAGE="ghcr.io/review/backend@sha256:"


def main():
    SUCCESS_MODES = {"success", "low-disk-recovers", "prune-keeps-two", "maintenance-unhealthy"}
    for mode in ("success", "legacy-failure", "compatible-failure", "rollback-failure",
                 "low-disk", "low-disk-recovers", "prune-keeps-two", "maintenance-unhealthy"):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            scripts=root/"infra/scripts"
            scripts.mkdir(parents=True)
            (scripts/"deploy.sh").write_text((ROOT/"infra/scripts/deploy.sh").read_text())
            for script in ("provision-db-roles.sh","verify-deploy.sh"):
                (scripts/script).write_text("#!/bin/sh\nexit 0\n")
            # SCRAPER_IMAGE is a leftover from a release made before the scraper was retired; a deploy must drop it.
            (root/".env").write_text("DOMAIN=review.invalid\nPOSTGRES_DB=jobapp\nMIGRATION_DATABASE_URL=unused-in-command-stub\nSCRAPER_IMAGE="+IMAGE+"c"*64+"\n")
            if mode in {"compatible-failure","rollback-failure","prune-keeps-two"}:
                (root/".release.env").write_text("ROLE_CONTRACT=security-v1\n"+"\n".join(f"{name}_IMAGE={IMAGE}{'b'*64}"for name in ("BACKEND","FRONTEND"))+"\nSCRAPER_IMAGE="+IMAGE+"c"*64+"\n")
            (root/"free_kb").write_text("100000\n" if mode.startswith("low-disk") else "10000000\n")
            binaries=root/"bin"
            binaries.mkdir()
            (binaries/"df").write_text("""#!/bin/sh
printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\\n/dev/x 100 1 %s 1%% /\\n' "$(cat "$FIXTURE/free_kb")"
""")
            (binaries/"docker").write_text("""#!/bin/sh
echo "$*" >> "$FIXTURE/events"
case "$1 $2" in
 "info --format") echo /var/lib/docker; exit 0 ;;
 "image inspect") for last; do :; done; printf 'sha256:id-%s\\n' "$(printf %s "$last" | tail -c 4)"; exit 0 ;;
 "image ls") printf 'sha256:id-aaaa\\nsha256:id-bbbb\\nsha256:id-old1\\nsha256:id-old2\\n'; exit 0 ;;
esac
if [ "$1" = rmi ]; then [ "$FIXTURE_MODE" != low-disk-recovers ] || echo 10000000 > "$FIXTURE/free_kb"; exit 0; fi
case "$*" in
 *'--pull never'*) [ "$FIXTURE_MODE" != rollback-failure ]; exit $? ;;
 *'--no-deps --wait'*maintenance*) [ "$FIXTURE_MODE" != maintenance-unhealthy ]; exit $? ;;
 *'up -d --no-build --wait'*) case "$FIXTURE_MODE" in success|low-disk-recovers|prune-keeps-two|maintenance-unhealthy) exit 0 ;; *) exit 1 ;; esac ;;
esac
exit 0
""")
            for command in ("sudo","curl"):
                (binaries/command).write_text("#!/bin/sh\nexit 0\n")
            for executable in binaries.iterdir():
                executable.chmod(0o755)
            env={**os.environ,"DEPLOY_MIN_FREE_MB":"4096","PATH":str(binaries)+os.pathsep+os.environ["PATH"],
                "FIXTURE":str(root),"FIXTURE_MODE":mode,"DEPLOY_SHA":"a"*40,"PREVIOUS_SHA":"c"*40,
                **{name+"_IMAGE":IMAGE+"a"*64 for name in ("BACKEND","FRONTEND")}}
            process=subprocess.run(["bash",str(scripts/"deploy.sh")],env=env,capture_output=True,text=True)
            events=(root/"events").read_text()
            if mode=="low-disk":
                assert process.returncode==1
                assert "not enough free disk space" in process.stderr and "97 MB is free" in process.stderr,process.stderr
                assert " pull " not in events and "up -d" not in events and "stop backend" not in events
                assert not (root/".release.env").exists()
            elif mode in SUCCESS_MODES:
                assert process.returncode==0,process.stderr
                removed=[line.split()[1] for line in events.splitlines() if line.startswith("rmi ")]
                if mode=="low-disk-recovers":
                    assert "Low disk space" in process.stderr and removed.count("sha256:id-old1")>=1
                if mode=="prune-keeps-two":
                    # the new release (aaaa) and the one it replaced (bbbb) are kept; every other image goes
                    assert sorted(set(removed))==["sha256:id-old1","sha256:id-old2"],removed
                if mode=="maintenance-unhealthy":
                    # A sick maintenance service only produces a warning: the release stands and nothing is rolled back.
                    assert "maintenance service is not healthy" in process.stderr
                    assert "----- maintenance diagnostics -----" in process.stderr and "----- end maintenance diagnostics -----" in process.stderr
                    assert "stop backend" not in events and "--pull never" not in events
                assert "sha256:id-aaaa" not in removed  # the release just deployed is never removed
                assert "Low disk space" not in process.stderr or mode=="low-disk-recovers"
                assert "ROLE_CONTRACT=security-v1"in(root/".release.env").read_text()
                assert IMAGE+"a"*64 in(root/".env").read_text()
                assert "SCRAPER_IMAGE" not in (root/".env").read_text()
                env_text=(root/".env").read_text()
                # An existing .env gets maintenance credentials exactly once, and they match each other.
                assert env_text.count("MAINTENANCE_DB_PASSWORD=")==1 and env_text.count("MAINTENANCE_DATABASE_URL=")==1
                password=env_text.split("MAINTENANCE_DB_PASSWORD=")[1].splitlines()[0]
                assert len(password)==64 and f"jobapp_maintenance:{password}@postgres:5432/jobapp" in env_text
                assert "scraper" not in events,events
            else:
                assert process.returncode==1
                if mode=="legacy-failure":
                    assert "--pull never"not in events
                    assert "stop backend worker maintenance beat"in events
                else:
                    assert "--no-deps --no-build --pull never"in events
                    if mode=="compatible-failure":
                        assert IMAGE+"b"*64 in(root/".env").read_text()
                    else:
                        assert "stop backend worker maintenance beat"in events
            print("PASS deployment decision:",mode)


if __name__=="__main__":main()
