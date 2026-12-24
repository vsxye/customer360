"""Provision staff access from a trusted terminal after running Alembic migrations."""

from __future__ import annotations

import argparse
import getpass
import re
import sys
import warnings

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.security import generate_password_hash

from app.db.session import SessionLocal
from app.db.staff_models import LoginThrottle, Staff, StaffSession

USERNAME = re.compile(r"[a-z0-9][a-z0-9._@-]{0,79}")
# Report grants are additive. Membership never grants access to individual CIFs.
DESK_ROLES = {
    "rm": "rm_reporting",
    "ceo": "ceo_reporting",
    "cfo": "cfo_reporting",
    "head-of-business": "business_reporting",
    "marketing": "marketing_reporting",
    "credit": "credit_reporting",
    "agency-banking": "agency_reporting",
}
ROLES = (
    "analyst",
    "bank_reporting",
    "customer_360_all",
    "private_profile",
    "admin",
    "demo_admin",
    *DESK_ROLES.values(),
)


def _private_input(prompt: str) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except getpass.GetPassWarning:
            raise ValueError("Private terminal input unavailable.") from None


def _read_password(stdin: bool) -> str:
    if stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = _private_input("New staff password: ")
        if _private_input("Repeat password: ") != password:
            raise ValueError("Passwords do not match.")
    if not 12 <= len(password) <= 256 or not password.strip() or not password.isprintable():
        raise ValueError("Use a non-blank, printable password between 12 and 256 characters.")
    return generate_password_hash(password)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for action in ("create", "reset-password", "set-access", "disable", "enable"):
        sub = commands.add_parser(action)
        sub.add_argument("username")
        if action == "create":
            sub.add_argument("--name", help="Display name for the workspace")
        if action in {"create", "reset-password"}:
            sub.add_argument(
                "--password-stdin", action="store_true", help="Read one line from stdin"
            )
        if action in {"create", "set-access"}:
            sub.add_argument("--role", action="append", choices=ROLES, default=[])
            sub.add_argument(
                "--cif", action="append", default=[], help="Grant this customer only (repeatable)"
            )
            sub.add_argument(
                "--prompt-cif",
                action="count",
                default=0,
                help="Privately enter one authorized CIF (repeat for each additional CIF)",
            )
    args = parser.parse_args(argv)
    username = args.username.strip().lower()
    if not USERNAME.fullmatch(username):
        parser.error("Use a 1–80 character staff username with letters, digits or ._@-")
    if args.command in {"create", "set-access"}:
        roles = sorted(set(args.role or ["analyst"]))
        try:
            for _ in range(args.prompt_cif):
                args.cif.append(_private_input("Authorized CIF: ").strip())
        except (ValueError, EOFError):
            parser.error("Private CIF entry unavailable. Access unchanged.")
        cifs = sorted(set(args.cif))
        if any(not re.fullmatch(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", cif) for cif in cifs):
            parser.error("Invalid CIF.")
        if cifs and "customer_360_all" in roles:
            parser.error("Choose a CIF list or customer_360_all.")
    if args.command == "create":
        name = (args.name or username).strip()
        if not name or len(name) > 120:
            parser.error("Use a display name with 1–120 characters.")
    try:
        if args.command in {"create", "reset-password"}:
            password_hash = _read_password(args.password_stdin)
        with SessionLocal.begin() as db:
            member = db.scalar(select(Staff).where(Staff.username == username).with_for_update())
            if args.command == "create":
                if member:
                    parser.error("Staff account already exists.")
                member = Staff(username=username, name=name, password_hash=password_hash)
                db.add(member)
            elif not member:
                parser.error("Unknown staff account.")
            else:
                # Password and access changes take effect in every browser immediately.
                db.execute(delete(StaffSession).where(StaffSession.staff_id == member.id))
                if args.command == "reset-password":
                    member.password_hash = password_hash
                elif args.command in {"disable", "enable"}:
                    member.enabled = args.command == "enable"
            if args.command in {"create", "set-access"}:
                member.roles = roles
                member.allowed_cifs = cifs
            db.execute(delete(LoginThrottle).where(LoginThrottle.bucket == f"user:{username}"))
    except IntegrityError:
        parser.error("Staff account could not be saved. Verify the username.")
    except (SQLAlchemyError, RuntimeError):
        parser.error("Staff database unavailable. Check connectivity and migrations.")
    except (ValueError, EOFError) as error:
        parser.error(str(error))
    print(f"Staff account {username} updated.")


if __name__ == "__main__":
    main()
