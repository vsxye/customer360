"""Live Oracle entity search, schema inspection, and AST-gated read-only SQL."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from sqlglot import exp, parse

from app.db.import_reporting import approved_columns
from app.services.oracle_service import execute_readonly_query, is_oracle_configured

# Never expose raw private identity/contact columns through ad-hoc or directory tools.
_BLOCKED_COLUMN_PATTERNS = (
    "cust_name",
    "email",
    "mobile",
    "phone",
    "telephone",
    "home_phone",
    "passport",
    "ppt_",
    "national_id",
    "nat_id",
    "unique_id",
    "dob",
    "date_of_birth",
    "birth",
    "address",
    "password",
    "passcode",
    "cvv",
    "otp",
    "pin",
    "ssn",
)

_FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|EXEC|EXECUTE|BEGIN|DECLARE|CALL|PRAGMA|DBMS_|UTL_|V\$|DBA_|ALL_USERS)\b",
    re.I,
)


def _approved_tables() -> dict[str, set[str]]:
    return {t.upper(): {c.upper() for c in cols} for t, cols in approved_columns().items()}


def _is_blocked_col(name: str) -> bool:
    low = name.lower()
    return any(tok in low for tok in _BLOCKED_COLUMN_PATTERNS)


def _clean_term(raw: str) -> str:
    term = re.sub(r"[^A-Za-z0-9 ._-]", "", (raw or "").strip())
    return re.sub(r"\s+", " ", term)[:80]


def search_rm_by_name(query: str, *, max_groups: int = 12) -> dict[str, Any]:
    """Search live Oracle for Relationship Managers by partial name (no customer PII)."""
    if not is_oracle_configured():
        return {"ok": False, "error": "oracle_not_configured", "matches": []}
    term = _clean_term(query)
    if len(term) < 2:
        return {"ok": False, "error": "query_too_short", "matches": []}

    pat = f"%{term.upper()}%"
    rows = execute_readonly_query(
        """
        SELECT
            TRIM(relationship_mngr) AS rm_name,
            COUNT(DISTINCT cust_no) AS customer_count,
            COUNT(DISTINCT rm_id) AS rm_id_count,
            MIN(rm_id) AS sample_rm_id,
            MIN(cif_branch) AS primary_branch,
            COUNT(DISTINCT cif_branch) AS branch_count
        FROM dtmas_cif_details_fcubs
        WHERE relationship_mngr IS NOT NULL
          AND UPPER(TRIM(relationship_mngr)) LIKE :pat
          AND UPPER(TRIM(relationship_mngr)) <> 'RETAIL'
        GROUP BY TRIM(relationship_mngr)
        ORDER BY customer_count DESC
        """,
        params={"pat": pat},
        timeout_ms=12000,
        max_rows=max_groups,
    )
    matches = []
    for row in rows:
        name = str(row.get("rm_name") or "").strip()
        if not name:
            continue
        id_rows = execute_readonly_query(
            """
            SELECT rm_id, COUNT(DISTINCT cust_no) AS customers
            FROM dtmas_cif_details_fcubs
            WHERE UPPER(TRIM(relationship_mngr)) = :exact_name
              AND rm_id IS NOT NULL
            GROUP BY rm_id
            ORDER BY customers DESC
            """,
            params={"exact_name": name.upper()},
            timeout_ms=8000,
            max_rows=10,
        )
        matches.append(
            {
                "rm_name": name,
                "customer_count": int(row.get("customer_count") or 0),
                "rm_id_count": int(row.get("rm_id_count") or 0),
                "primary_branch": row.get("primary_branch"),
                "branch_count": int(row.get("branch_count") or 0),
                "rm_ids": [
                    {"rm_id": r["rm_id"], "customers": int(r.get("customers") or 0)}
                    for r in id_rows
                ],
            }
        )
    return {
        "ok": True,
        "source": "oracle-live",
        "query": term,
        "match_count": len(matches),
        "matches": matches,
    }


def _latest_full_oracle_date() -> str:
    rows = execute_readonly_query(
        """
        SELECT MAX(exec_date) AS latest_day
        FROM (
            SELECT exec_date FROM tvmas_cl_details
            WHERE exec_date = TRUNC(exec_date)
            GROUP BY exec_date
            HAVING COUNT(*) > 100
        )
        """,
        timeout_ms=6000,
        max_rows=1,
    )
    raw = (rows[0] if rows else {}).get("latest_day")
    return str(raw)[:10] if raw else "2025-12-31"


def get_rm_dossier(rm_name_or_id: str, as_of_date: str | None = None) -> dict[str, Any]:
    """Retrieve live Oracle portfolio summary for an RM by exact name or RM ID (no customer PII)."""
    if not is_oracle_configured():
        return {"ok": False, "error": "oracle_not_configured"}
    term = _clean_term(rm_name_or_id)
    if not term:
        return {"ok": False, "error": "empty_rm_identifier"}
    requested = (as_of_date or "")[:10] or _latest_full_oracle_date()
    try:
        target_dt = dt.date.fromisoformat(requested)
    except ValueError:
        requested = _latest_full_oracle_date()
        target_dt = dt.date.fromisoformat(requested)

    # Resolve exact RM name (whether caller supplied an RM ID or an RM name)
    name_rows = execute_readonly_query(
        """
        SELECT DISTINCT TRIM(relationship_mngr) AS rm_name
        FROM dtmas_cif_details_fcubs
        WHERE (UPPER(rm_id) = :val OR UPPER(TRIM(relationship_mngr)) = :val)
          AND relationship_mngr IS NOT NULL
          AND UPPER(TRIM(relationship_mngr)) <> 'RETAIL'
        """,
        params={"val": term.upper()},
        timeout_ms=8000,
        max_rows=5,
    )
    if not name_rows:
        return {"ok": False, "error": "rm_not_found", "query": term}
    rm_name = str(name_rows[0]["rm_name"])

    def query_for_date(exec_dt: dt.date) -> dict[str, Any]:
        dep = execute_readonly_query(
            """
            SELECT
                COUNT(DISTINCT c.cif_acc_num) AS deposit_accounts,
                SUM(c.acc_current_bal_lcy) AS total_deposit_lcy,
                COUNT(DISTINCT CASE WHEN c.acc_dormant_stat = 'Y' THEN c.cif_acc_num END) AS dormant_accounts
            FROM tvmas_cas_details c
            JOIN dtmas_cif_details_fcubs f ON f.cust_no = c.cif_no
            WHERE UPPER(TRIM(f.relationship_mngr)) = :name
              AND c.exec_date = :dt
            """,
            params={"name": rm_name.upper(), "dt": exec_dt},
            timeout_ms=12000,
            max_rows=1,
        )
        loans = execute_readonly_query(
            """
            SELECT
                COUNT(DISTINCT l.lon_acc_no) AS loan_accounts,
                SUM(l.total_outstanding) AS total_outstanding,
                SUM(l.total_arr) AS total_arrears,
                COUNT(DISTINCT CASE WHEN l.od_days > 0 THEN l.lon_acc_no END) AS overdue_loans
            FROM tvmas_cl_details l
            JOIN dtmas_cif_details_fcubs f ON f.cust_no = l.cif_id
            WHERE UPPER(TRIM(f.relationship_mngr)) = :name
              AND l.exec_date = :dt
            """,
            params={"name": rm_name.upper(), "dt": exec_dt},
            timeout_ms=12000,
            max_rows=1,
        )
        d0 = dep[0] if dep else {}
        l0 = loans[0] if loans else {}
        return {
            "deposit_accounts": int(d0.get("deposit_accounts") or 0),
            "total_deposit_lcy": d0.get("total_deposit_lcy"),
            "dormant_accounts": int(d0.get("dormant_accounts") or 0),
            "loan_accounts": int(l0.get("loan_accounts") or 0),
            "total_outstanding": l0.get("total_outstanding"),
            "total_arrears": l0.get("total_arrears"),
            "overdue_loans": int(l0.get("overdue_loans") or 0),
        }

    meta = execute_readonly_query(
        """
        SELECT
            COUNT(DISTINCT cust_no) AS customers,
            COUNT(DISTINCT rm_id) AS rm_id_count,
            COUNT(DISTINCT cif_branch) AS branch_count,
            MIN(cif_branch) AS primary_branch,
            MIN(cust_type) AS sample_cust_type,
            MAX(cif_creation_date) AS latest_cif_date
        FROM dtmas_cif_details_fcubs
        WHERE UPPER(TRIM(relationship_mngr)) = :name
        """,
        params={"name": rm_name.upper()},
        timeout_ms=10000,
        max_rows=1,
    )
    m0 = meta[0] if meta else {}
    effective_date = requested
    portfolio = query_for_date(target_dt)
    fallback_note = ""
    if portfolio["deposit_accounts"] == 0 and portfolio["loan_accounts"] == 0:
        latest_full = _latest_full_oracle_date()
        if latest_full != requested:
            effective_date = latest_full
            portfolio = query_for_date(dt.date.fromisoformat(latest_full))
            fallback_note = (
                f"No deposit/loan rows existed on {requested}; automatically retrieved latest full Oracle date {latest_full}."
            )

    return {
        "ok": True,
        "source": "oracle-live",
        "rm_name": rm_name,
        "as_of_date": effective_date,
        "requested_date": requested,
        "date_note": fallback_note,
        "customers": int(m0.get("customers") or 0),
        "rm_id_count": int(m0.get("rm_id_count") or 0),
        "branch_count": int(m0.get("branch_count") or 0),
        "primary_branch": m0.get("primary_branch"),
        "latest_cif_date": str(m0.get("latest_cif_date") or "")[:10] or None,
        "portfolio": portfolio,
    }


def search_branch_by_name(query: str) -> dict[str, Any]:
    if not is_oracle_configured():
        return {"ok": False, "error": "oracle_not_configured", "matches": []}
    term = _clean_term(query)
    if len(term) < 2:
        return {"ok": False, "error": "query_too_short", "matches": []}
    pat = f"%{term.upper()}%"
    rows = execute_readonly_query(
        """
        SELECT branch_code, branch_name
        FROM dtmas_brn_details_fcubs
        WHERE UPPER(branch_name) LIKE :pat OR UPPER(branch_code) LIKE :pat
        ORDER BY branch_name
        """,
        params={"pat": pat},
        timeout_ms=8000,
        max_rows=20,
    )
    return {
        "ok": True,
        "source": "oracle-live",
        "query": term,
        "match_count": len(rows),
        "matches": rows,
    }


def describe_oracle_schema(table_filter: str = "") -> dict[str, Any]:
    """Inspect approved live Oracle tables and non-PII columns."""
    if not is_oracle_configured():
        return {"ok": False, "error": "oracle_not_configured", "tables": {}}
    approved = _approved_tables()
    filt = _clean_term(table_filter).upper()
    target_names = [
        name for name in sorted(approved) if not filt or filt in name
    ]
    tables: dict[str, list[str]] = {}
    for name in target_names[:30]:
        rows = execute_readonly_query(
            """
            SELECT column_name, data_type
            FROM all_tab_columns
            WHERE table_name = :tname
            ORDER BY column_id
            """,
            params={"tname": name},
            timeout_ms=6000,
            max_rows=120,
        )
        safe_cols = []
        seen = set()
        for row in rows:
            col = str(row.get("column_name") or "").upper()
            if not col or col in seen or _is_blocked_col(col):
                continue
            if col in approved[name]:
                seen.add(col)
                safe_cols.append(f"{col} ({row.get('data_type')})")
        if safe_cols:
            tables[name] = safe_cols
    return {
        "ok": True,
        "source": "oracle-live",
        "table_count": len(tables),
        "tables": tables,
    }


def validate_safe_readonly_sql(raw_sql: str) -> tuple[bool, str, str]:
    """Validate an ad-hoc Oracle SELECT with sqlglot AST, table allowlist, and PII column blocks."""
    sql = (raw_sql or "").strip().rstrip(";")
    if not sql or len(sql) > 2500:
        return False, "SQL query is empty or too long.", ""
    if ";" in sql or "--" in sql or "/*" in sql or "@" in sql:
        return False, "Multiple statements, comments, and DB links are blocked.", ""
    if _FORBIDDEN_SQL.search(sql):
        return False, "Forbidden SQL keyword detected.", ""
    try:
        stmts = [s for s in parse(sql, read="oracle") if s is not None]
    except Exception as exc:
        return False, f"SQL parse failed ({type(exc).__name__}).", ""
    if len(stmts) != 1 or not isinstance(stmts[0], (exp.Select, exp.Union)):
        return False, "Only a single SELECT query is permitted.", ""
    tree = stmts[0]
    if tree.find(exp.Into) or tree.find(exp.Lock):
        return False, "SELECT INTO and locking clauses are blocked.", ""

    ctes = {cte.alias_or_name.upper() for cte in tree.find_all(exp.CTE) if cte.alias_or_name}
    approved = _approved_tables()
    used_tables = set()
    for tbl in tree.find_all(exp.Table):
        tname = (tbl.name or "").upper()
        if not tname or tname in ctes:
            continue
        if tname not in approved:
            return False, f"Table {tname} is outside the 24 approved reporting tables.", ""
        used_tables.add(tname)
    if not used_tables:
        return False, "Query must reference at least one approved reporting table.", ""

    for star in tree.find_all(exp.Star):
        if not isinstance(star.parent, exp.Count):
            return False, "SELECT * is blocked; specify explicit non-PII columns.", ""
    for col in tree.find_all(exp.Column):
        cname = (col.name or "").upper()
        if _is_blocked_col(cname):
            return False, f"Blocked sensitive column: {cname}.", ""

    wrapped = f"SELECT * FROM ({sql}) c360_q WHERE ROWNUM <= 50"
    return True, "ok", wrapped


def run_safe_readonly_sql(raw_sql: str) -> dict[str, Any]:
    """Execute one AST-validated, PII-filtered, ROWNUM-capped read-only Oracle SELECT."""
    if not is_oracle_configured():
        return {"ok": False, "error": "oracle_not_configured"}
    valid, reason, safe_sql = validate_safe_readonly_sql(raw_sql)
    if not valid:
        return {"ok": False, "error": "sql_blocked", "reason": reason}
    try:
        rows = execute_readonly_query(
            safe_sql,
            params={},
            timeout_ms=10000,
            max_rows=50,
            allow_catalog_cte=True,
        )
        return {
            "ok": True,
            "source": "oracle-live",
            "row_count": len(rows),
            "rows": rows,
        }
    except Exception as exc:
        code = re.search(r"\b(?:ORA|DPY)-\d{4,5}\b", str(exc))
        return {
            "ok": False,
            "error": code[0] if code else type(exc).__name__,
        }
