"""Migrate a disposable PostgreSQL database and verify roles and token races."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import uuid
import tempfile
import shutil

import psycopg
from psycopg import sql as pgsql
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[2]


def command(args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs).stdout.strip()


def main():
    name = "database-security-" + uuid.uuid4().hex[:12]
    password = secrets.token_hex(24)
    env = {**os.environ, "POSTGRES_PASSWORD": password, "APP_DB_PASSWORD": password,"WORKER_DB_PASSWORD":password,"MAINTENANCE_DB_PASSWORD":password}
    image = "postgres:16-alpine@sha256:aa6cb33cf4c19c765cefcf48d96176258800870a9a1e930ad126200f9d825139"
    try:
        command(["docker", "run", "-d", "--name", name, "-p", "127.0.0.1::5432", "-e", "POSTGRES_PASSWORD",
            "-e", "APP_DB_PASSWORD", "-e", "WORKER_DB_PASSWORD", "-e", "MAINTENANCE_DB_PASSWORD", "-e", "POSTGRES_USER=postgres", image], env=env)
        address = command(["docker", "port", name, "5432/tcp"]).splitlines()[0]
        host, port = address.split(":")
        for attempt in range(60):
            try:
                admin = psycopg.connect(host=host, port=port, user="postgres", password=password, dbname="postgres", autocommit=True)
                break
            except psycopg.OperationalError:
                if attempt == 59:
                    raise
                time.sleep(0.5)
        dsn = f"postgresql+psycopg://postgres:{password}@{address}/postgres"
        test_env = {**env, "APP_ENV":"test", "SERVICE_ROLE":"api", "DATABASE_URL":dsn,
            "REDIS_URL":"redis://127.0.0.1:6379/15", "SESSION_SECRET":secrets.token_hex(32),
            "PASSWORD_RESET_SECRET":secrets.token_hex(32), "UPLOAD_DIR":str(ROOT/".tmp/test-uploads"),
            "RISK_ENGINE_DATA_DIR":str(ROOT/".tmp/test-risk-postgres")}
        command([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT/"backend", env=test_env)
        script = (ROOT/"infra/scripts/provision-db-roles.sh").read_text()
        sql = script.split("<<'SQL'\n",1)[1].split("\nSQL",1)[0]
        # Production still has the retired scraper role with its old login and grants. Provisioning must disable it.
        admin.execute(pgsql.SQL("CREATE ROLE jobapp_scraper LOGIN PASSWORD {}").format(pgsql.Literal(password)))
        admin.execute("GRANT INSERT ON audit_logs TO jobapp_scraper")
        command(["docker","exec","-i",name,"psql","-X","-q","-v","ON_ERROR_STOP=1","-U","postgres"], input=sql)
        assert admin.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname='jobapp_scraper'").fetchone() == (False,)
        assert admin.execute("SELECT has_table_privilege('jobapp_scraper','audit_logs','INSERT')").fetchone() == (False,)
        admin.close()
        with psycopg.connect(host=host, port=port, user="jobapp_runtime", password=password, dbname="postgres", autocommit=True) as runtime:
            assert runtime.execute("SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone() == (False,)
            # Account erasure may blank personal detail on audit rows, and nothing else on them.
            runtime.execute("INSERT INTO audit_logs (user_id, event_type, outcome, ip_address, user_agent, details_json) "
                "VALUES (987654, 'probe.row', 'SUCCESS', '203.0.113.9', 'probe-agent', '{\"k\": 1}')")
            runtime.execute("UPDATE audit_logs SET ip_address=NULL, user_agent=NULL, details_json=NULL, subject_deleted_at=now() WHERE user_id=987654")
            assert runtime.execute("SELECT ip_address, user_agent, details_json FROM audit_logs WHERE user_id=987654").fetchone() == (None, None, None)
            for sql_attempt in ("CREATE TABLE forbidden(id int)", "DELETE FROM audit_logs", "UPDATE audit_logs SET event_type='tampered'",
                                "UPDATE audit_logs SET user_id=1", "UPDATE audit_logs SET outcome='FAILURE'", "UPDATE audit_logs SET created_at=now()"):
                try:
                    runtime.execute(sql_attempt)
                except psycopg.errors.InsufficientPrivilege:
                    pass
                else:
                    raise AssertionError("Runtime privilege exceeded")
        try:
            psycopg.connect(host=host, port=port, user="jobapp_scraper", password=password, dbname="postgres")
        except psycopg.OperationalError:
            pass
        else:
            raise AssertionError("The retired scraper role can still sign in")
        with psycopg.connect(host=host,port=port,user="jobapp_worker",password=password,dbname="postgres",autocommit=True) as worker:
            for table in ("users","sessions","password_reset_tokens","email_change_tokens"):
                try:worker.execute(f"SELECT * FROM {table}")
                except psycopg.errors.InsufficientPrivilege:pass
                else:raise AssertionError("Private worker accessed authentication data")
        with psycopg.connect(host=host,port=port,user="jobapp_maintenance",password=password,dbname="postgres",autocommit=True) as maintenance:
            assert maintenance.execute("SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone() == (False,)
            # It reads and erases user data and applies audit retention, but cannot change history or the schema.
            maintenance.execute("SELECT count(*) FROM users")
            maintenance.execute("INSERT INTO audit_logs (user_id, event_type, outcome) VALUES (987655, 'probe.retention', 'SUCCESS')")
            maintenance.execute("DELETE FROM audit_logs WHERE user_id=987655")
            for sql_attempt in ("CREATE TABLE forbidden(id int)", "UPDATE audit_logs SET event_type='tampered'",
                                "UPDATE audit_logs SET outcome='FAILURE'", "SELECT * FROM alembic_version"):
                try:
                    maintenance.execute(sql_attempt)
                except psycopg.errors.InsufficientPrivilege:
                    pass
                else:
                    raise AssertionError("Maintenance privilege exceeded")
        print("PASS restricted roles: no DDL, no audit tampering, retired scraper role cannot sign in")

        os.environ.update(test_env)
        sys.path.insert(0,str(ROOT/"backend"))
        from app.models.account import User, PasswordResetToken
        from app.security.passwords import hash_password
        from app.security.tokens import hash_token
        from app.core.config import get_settings
        from app.services.auth import confirm_password_reset, utc_now
        settings = get_settings()
        engine = create_engine(f"postgresql+psycopg://jobapp_runtime:{password}@{address}/postgres", hide_parameters=True)
        with Session(engine) as db:
            user = User(email="race@example.test",password_hash=hash_password("BeforePassword123"),role="USER",is_active=True,failed_login_count=0,totp_enabled=False)
            db.add(user);db.flush()
            db.add(PasswordResetToken(user_id=user.id,token_hash=hash_token("R"*43,settings.password_reset_secret),expires_at=utc_now()+timedelta(minutes=5)))
            db.commit()
        def reset():
            with Session(engine) as db:
                try:
                    confirm_password_reset(db,None,settings,token="R"*43,new_password="AfterPassword456")
                    return "success"
                except ValueError:
                    return "rejected"
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _:reset(),range(2)))
        assert sorted(results) == ["rejected","success"], results
        engine.dispose()
        print("PASS concurrent reset: exactly one request consumes the token")
        gpg = shutil.which("gpg") or "C:/Program Files/Git/usr/bin/gpg.exe"
        (ROOT/".tmp").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/".tmp") as directory:
            folder=Path(directory)
            key=folder/"passphrase"
            key.write_text(secrets.token_hex(32))
            dump=folder/"postgres.dump"
            with dump.open("wb") as output:
                subprocess.run(["docker","exec",name,"pg_dump","-U","postgres","-Fc"],stdout=output,check=True)
            encrypted=folder/"postgres.dump.gpg"
            restored=folder/"restored.dump"
            for args in (["--symmetric","--cipher-algo","AES256","-o",str(encrypted),str(dump)],
                         ["--decrypt","-o",str(restored),str(encrypted)]):
                command([gpg,"--batch","--yes","--pinentry-mode","loopback","--passphrase-file",str(key),*args])
            assert dump.read_bytes()==restored.read_bytes()
            command(["docker","exec",name,"createdb","-U","postgres","restore_probe"])
            with restored.open("rb") as source:
                subprocess.run(["docker","exec","-i",name,"pg_restore","-U","postgres","-d","restore_probe","--single-transaction","--exit-on-error"],stdin=source,check=True,capture_output=True)
            restored_count=command(["docker","exec",name,"psql","-U","postgres","-d","restore_probe","-tAc","SELECT count(*) FROM users"])
            assert restored_count=="1"
        print("PASS encrypted PostgreSQL backup: GPG round-trip and transactional restore retain the user record")
    finally:
        subprocess.run(["docker","rm","-f","-v",name],capture_output=True)


if __name__ == "__main__":
    main()
