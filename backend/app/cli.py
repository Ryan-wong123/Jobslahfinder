from __future__ import annotations

import argparse
import getpass
import sys
import secrets

from sqlalchemy.exc import SQLAlchemyError

from app.core.database import SessionLocal
from app.services.admin_bootstrap import InitialAdminCreationError, create_initial_admin

MIGRATION_HELP = (
    "Database is not ready. Apply migrations first with: "
    "docker compose run --rm backend alembic upgrade head"
)


def prompt_password() -> str:
    password = getpass.getpass("Initial admin password: ")
    confirmation = getpass.getpass("Confirm initial admin password: ")
    if password != confirmation:
        raise InitialAdminCreationError("Passwords do not match.")
    return password


def create_initial_admin_command(args: argparse.Namespace) -> int:
    password = prompt_password()
    with SessionLocal() as db:
        user = create_initial_admin(db, email=args.email, password=password)
    print(f"Initial admin created for {user.email}.")
    return 0


def re_erase_command(args: argparse.Namespace) -> int:
    """Erase accounts again after a backup restore brought deleted users' data back (FR-029)."""
    from app.services.accounts import re_erase_users

    if not args.yes:
        print("Refusing to run without --yes. Check the ids against the list saved before the restore.", file=sys.stderr)
        return 2
    with SessionLocal() as db:
        done, skipped = re_erase_users(db, args.user_ids)
    print(f"Erased {len(done)} account(s); skipped {len(skipped)} (missing or admin).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Operational commands for the secure job platform.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_admin = subparsers.add_parser(
        "create-initial-admin",
        description="Create the first admin account. Refuses to run after an admin exists.",
    )
    create_admin.add_argument("--email", required=True, help="Email address for the initial admin.")
    create_admin.set_defaults(func=create_initial_admin_command)

    re_erase = subparsers.add_parser(
        "re-erase-users",
        description="Erase the listed user ids again after restoring a backup. Never touches admins.",
    )
    re_erase.add_argument("--user-ids", required=True, type=lambda v: [int(x) for x in v.split(",") if x.strip()],
                          help="Comma-separated ids deleted since the backup was taken.")
    re_erase.add_argument("--yes", action="store_true", help="Confirm the erasure.")
    re_erase.set_defaults(func=re_erase_command)

    initialize = subparsers.add_parser("initialize-risk-engine", help="Initialize protected risk-engine state once.")
    initialize.set_defaults(func=initialize_risk_engine_command)

    return parser


def initialize_risk_engine_command(args: argparse.Namespace) -> int:
    from risk_engine import config
    try:
        config.write_engine_state_atomically(secrets.token_urlsafe(32))
    except FileExistsError:
        print("Risk engine already initialized or initialization locked.", file=sys.stderr)
        return 1
    print("Risk engine initialized. Credential stored in protected storage; no secret printed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (InitialAdminCreationError, ValueError) as exc:
        print(f"Unable to create initial admin: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print(f"Unable to create initial admin: {MIGRATION_HELP}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
