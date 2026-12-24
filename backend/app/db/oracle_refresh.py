"""Single-use interactive Oracle reader. Credentials live only in this process."""

import argparse
import re

from app.config import settings
from app.db.import_reporting import import_snapshot
from app.db.staff import _private_input


def refresh(owner=None, expected_rows=None, check_only=False):
    if (
        settings.demo_only
        or settings.demo_enabled
        or settings.reporting_backend != "postgres"
        or settings.oracle_dsn
        or settings.oracle_user
        or settings.oracle_password
    ):
        raise SystemExit("Run this reader in the isolated company import service.")
    print("Use a read-only Oracle account on the approved network. Inputs are hidden.")
    try:
        settings.oracle_dsn = _private_input("Oracle DSN (host:port/service or JDBC URL): ").strip()
        settings.oracle_user = _private_input("Oracle read-only username: ").strip()
        settings.oracle_password = _private_input("Oracle password: ")
        if not all((settings.oracle_dsn, settings.oracle_user, settings.oracle_password)):
            raise ValueError
        if not owner:
            owner = (
                _private_input("Source schema owner (Enter for current schema): ").strip() or None
            )
        print(
            "Checking Oracle access, columns and row counts. Keep the connection open.",
            flush=True,
        )
        import_snapshot(owner=owner, expected_rows=expected_rows, check_only=check_only)
    except (Exception, KeyboardInterrupt) as exc:
        # Avoid echoing input, SQL, DSNs, row contents or driver exceptions.
        code = re.search(r"\b(?:ORA|DPY)-\d{4,5}\b", str(exc))
        status = f" ({code[0]})" if code else ""
        hint = "Check VPN, Docker network access, credentials, source owner, SELECT grants, disk and counts."
        if isinstance(exc, ValueError):
            hint = "Check the private inputs, schema name, column types and expected row count."
        elif "count mismatch" in str(exc).lower():
            hint = (
                "The copied row count did not reconcile. Verify the exact source counts and retry."
            )
        elif "another reporting import" in str(exc).lower():
            hint = "Wait for the other import to finish and retry."
        raise SystemExit(f"Company import did not complete{status}. {hint}") from None
    finally:
        settings.oracle_dsn = settings.oracle_user = settings.oracle_password = ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-schema")
    parser.add_argument("--expected-rows", type=int)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    refresh(args.source_schema, args.expected_rows, args.check_only)


if __name__ == "__main__":
    main()
