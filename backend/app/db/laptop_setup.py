"""Set up the local Windows workspace, keeping bank and demo data separate."""

import argparse
from urllib.parse import urlsplit

from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.engine import make_url

from alembic import command
from app.config import settings
from app.db import staff
from app.db.session import SessionLocal, check_postgres
from app.db.staff_models import Staff
from app.services.redis_cache import check_redis
from app.services.reporting_store import reporting_status


def first_user():
    with SessionLocal() as db:
        if db.scalar(select(Staff.id).limit(1)) is not None:
            return
    print("Create your first local staff account. No permissions are granted implicitly.")
    username = input("Username: ").strip()
    print("Choose the numbered permissions authorized for this account, separated by spaces.")
    grants = [
        ("All portfolio reports (excludes customer files)", "bank_reporting"),
        ("All customer files (only if authorized)", "customer_360_all"),
        ("Specific customer files (private identifier prompts)", "analyst"),
        *(
            (board.replace("-", " ").upper() + " reports", role)
            for board, role in staff.DESK_ROLES.items()
        ),
        ("Audited private profile access (requires customer permission)", "private_profile"),
    ]
    for i, (description, _) in enumerate(grants, 1):
        print(f"  {i}. {description}")
    raw = input("Access numbers: ").replace(",", " ").split()
    if not raw or any(i not in {str(x) for x in range(1, len(grants) + 1)} for i in raw):
        raise SystemExit("Select at least one listed permission. Restart setup to continue.")
    selected_roles = {grants[int(value) - 1][1] for value in raw}
    if "private_profile" in selected_roles and not {"analyst", "customer_360_all"} & selected_roles:
        raise SystemExit("Private profile access also requires a customer grant.")
    args = ["create", username]
    for value in dict.fromkeys(raw):
        role = grants[int(value) - 1][1]
        args.extend(["--role", role])
        if role == "analyst":
            count = input("Number of authorized customer identifiers (1 to 100): ")
            if not count.isdecimal() or not 1 <= int(count) <= 100:
                raise SystemExit("Choose 1 to 100 customers. Restart setup to continue.")
            args.extend(["--prompt-cif"] * int(count))
    print("Choose a unique password of 12 to 256 characters.")
    staff.main(args)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["prepare", "verify", "status"])
    task = parser.parse_args().task
    if not (
        settings.app_env == "workstation"
        and settings.auth_enabled
        and not settings.demo_only
        and not settings.demo_enabled
        and settings.reporting_backend == "postgres"
        and make_url(settings.postgres_url).database == "customer360_local"
        and urlsplit(settings.postgres_dsn).path == "/customer360_local"
        and not any((settings.oracle_dsn, settings.oracle_user, settings.oracle_password))
    ):
        raise SystemExit("Use the local PostgreSQL workspace for laptop setup.")
    if task == "prepare":
        command.upgrade(Config("alembic.ini"), "head")
        first_user()
        return
    status = reporting_status()
    if task == "status":
        print("READY" if status.get("available") else "MISSING")
        return
    if not check_postgres().startswith("connected") or check_redis() != "connected":
        raise SystemExit("PostgreSQL or Redis is unavailable. Check local services.")
    if not status.get("available") or status.get("tables") != 24:
        raise SystemExit(
            "No compatible 24-table snapshot is ready. Run setup and select an approved source."
        )
    print(f"Verified {status['rows']:,} rows across {status['tables']} tables.")
    print("Reporting date", status.get("latest_reporting_date") or status["snapshot_at"][:10])


if __name__ == "__main__":
    main()
