"""Oracle schema metadata and legacy offline SQL validation."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "data" / "oracle_schema_snapshot.json"

FORBIDDEN_SQL_PATTERNS = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|MERGE|ALTER|DROP|CREATE|TRUNCATE|GRANT|REVOKE|RENAME|"
    r"BEGIN|DECLARE|EXEC|EXECUTE|CALL|COMMIT|ROLLBACK|SAVEPOINT|LOCK|COMMENT|"
    r"EXPLAIN|ANALYZE|PURGE|FLASHBACK|SHUTDOWN|STARTUP|OUTFILE|DUMPFILE|"
    r"INTO\s+OUTFILE|DBMS_\w+|UTL_\w+|CTX_\w+|OWA_\w+|WPG_\w+|SDO_\w+|CTXSYS|ORDSYS|"
    r"HTTPURITYPE|DBURITYPE|XDBURITYPE|XMLTYPE|SYS_CONTEXT|XP_\w+|"
    r"ALL_USERS|ALL_TABLES|ALL_TAB_COLUMNS|USER_TABLES|USER_OBJECTS|USER_PASSWORD|"
    r"DBA_\w+|V\$[A-Z0-9_]+|GV\$[A-Z0-9_]+|SYS\.)\b",
    re.I,
)
COMMENT_PATTERN = re.compile(r"--|/\*|\*/")
# High-value core banking tables always prioritized in schema prompts
CORE_PRIORITY_TABLES = (
    "DTMAS_CIF_DETAILS_FCUBS",
    "DTMAS_BRN_DETAILS_FCUBS",
    "TVMAS_CAS_DETAILS",
    "TVMAS_CL_DETAILS",
    "TVMAS_LD_DEPOSIT",
    "TVMAS_ACCOUNT_PRODUCTS",
    "TVMAS_ACCOUNT_PRODUCTS_LOANS",
    "TVMAS_TRANSACTION_CHANNEL",
    "TVMAS_GL_DET",
    "TVMAS_CAS_COUNT_DET",
    "FTMAS_ATN_BALANCE_FCUBS",
    "FTMAS_ATN_REVENUE_DETAILS_FCUBS",
    "FTMAS_FT_FUND_TRANSFER_FCUBS",
    "CLTB_ACCOUNT_MASTER_FCUBS",
    "CLTB_AMOUNT_PAID_FCUBS",
    "VW_GL_BAL",
    "NIM_REPORT",
    "SIASTM_REP_MAINT_DETAIL",
    "DTMAS_TIME_SERIES",
    "DTMAS_ELCM_FACILITY_FCUBS",
    "FTMAS_ELCM_FACILITY_FCUBS",
)

_snapshot_cache: dict[str, Any] | None = None
_allowed_cache: set[str] | None = None


def _load_snapshot() -> dict[str, Any]:
    global _snapshot_cache, _allowed_cache
    if _snapshot_cache is not None:
        return _snapshot_cache
    if not SCHEMA_PATH.exists():
        _snapshot_cache = {"schema": "ADWHS", "table_count": 0, "view_count": 0, "tables": [], "views": [], "columns": {}}
        _allowed_cache = set()
        return _snapshot_cache
    try:
        data = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        _snapshot_cache = data
        names: set[str] = set()
        for row in data.get("tables", []):
            name = str(row.get("table_name", "")).upper()
            if re.fullmatch(r"[A-Z][A-Z0-9_$]{1,60}", name) and not name.startswith(("BIN$", "SYS_", "DBA_", "ALL_")):
                names.add(name)
        for row in data.get("views", []):
            name = str(row.get("view_name", "")).upper()
            if re.fullmatch(r"[A-Z][A-Z0-9_$]{1,60}", name) and not name.startswith(("BIN$", "SYS_", "DBA_", "ALL_")):
                names.add(name)
        for name in data.get("columns", {}):
            uname = str(name).upper()
            if re.fullmatch(r"[A-Z][A-Z0-9_$]{1,60}", uname):
                names.add(uname)
        _allowed_cache = names
        return _snapshot_cache
    except (OSError, ValueError):
        _snapshot_cache = {"schema": "ADWHS", "table_count": 0, "view_count": 0, "tables": [], "views": [], "columns": {}}
        _allowed_cache = set()
        return _snapshot_cache


def allowed_objects() -> set[str]:
    _load_snapshot()
    return set(_allowed_cache or ())


def schema_summary() -> dict[str, Any]:
    snap = _load_snapshot()
    cols = snap.get("columns", {})
    core_list = []
    for name in CORE_PRIORITY_TABLES:
        if name in cols:
            core_list.append({
                "name": name,
                "column_count": len(cols[name]),
                "sample_columns": [c["name"] for c in cols[name][:10]],
            })
    return {
        "schema": snap.get("schema", "ADWHS"),
        "table_count": snap.get("table_count", len(snap.get("tables", []))),
        "view_count": snap.get("view_count", len(snap.get("views", []))),
        "indexed_detailed_objects": len(cols),
        "core_objects": core_list,
    }


def find_relevant_tables(prompt: str, limit: int = 4) -> list[str]:
    snap = _load_snapshot()
    cols: dict[str, list[dict[str, str]]] = snap.get("columns", {})
    tokens = {t.lower() for t in re.findall(r"[a-zA-Z][a-zA-Z0-9_]{2,}", prompt)}
    stop = {"the", "and", "for", "with", "from", "what", "how", "show", "give", "list", "top", "all", "are", "this", "that", "have", "has", "can", "who", "when", "where", "which", "does", "about", "across", "per", "total", "average", "avg", "count", "sum", "number", "many", "much", "by", "in", "of", "to", "me", "my", "our", "please", "widget", "chart", "table", "graph"}
    keywords = tokens - stop

    # Prefer curated core fact/dim tables first so Qwen always stays within a compact reliable context.
    lower_prompt = prompt.lower()
    priority: list[str] = []
    if re.search(r"\b(account|accounts|deposit|deposits|savings|dormant|frozen|balance|balances|casa)\b", lower_prompt):
        priority.append("TVMAS_CAS_DETAILS")
    if re.search(r"\b(loan|loans|npl|overdue|arrears|borrower|disburs|financed)\b", lower_prompt):
        priority.append("TVMAS_CL_DETAILS")
    if re.search(r"\b(branch|branches)\b", lower_prompt):
        priority.append("DTMAS_BRN_DETAILS_FCUBS")
    if re.search(r"\b(customer|customers|cif|segment|kyc|retail|hni|cib)\b", lower_prompt):
        priority.append("DTMAS_CIF_DETAILS_FCUBS")
    if re.search(r"\b(transaction|transactions|inflow|outflow|cash\s+flow|debit|credit)\b", lower_prompt):
        priority.append("FTMAS_ATN_BALANCE_FCUBS")
    if re.search(r"\b(channel|ussd|digital|mobile)\b", lower_prompt):
        priority.append("TVMAS_TRANSACTION_CHANNEL")
    if re.search(r"\b(fee|fees|revenue|income|expense|profit|pnl|p&l|gl|cost)\b", lower_prompt):
        priority.extend(["TVMAS_GL_DET", "VW_GL_BAL"])
    if re.search(r"\b(transfer|fx|cross[- ]border|swift)\b", lower_prompt):
        priority.append("FTMAS_FT_FUND_TRANSFER_FCUBS")
    if re.search(r"\b(limit|facility|collateral|utilisation|utilization)\b", lower_prompt):
        priority.extend(["DTMAS_ELCM_FACILITY_FCUBS", "FTMAS_ELCM_FACILITY_FCUBS"])

    chosen: list[str] = [name for name in dict.fromkeys(priority) if name in cols]
    if len(chosen) >= limit:
        return chosen[:limit]

    scored: list[tuple[int, str]] = []
    for name, col_list in cols.items():
        if name in chosen or name.startswith(("#", "BIN$", "A1", "TMP_", "TEMP_")):
            continue
        lname = name.lower()
        score = 6 if name in CORE_PRIORITY_TABLES else 0
        for kw in keywords:
            if kw in lname:
                score += 6
        col_names_str = " ".join(c["name"].lower() for c in col_list)
        for kw in keywords:
            if kw in col_names_str:
                score += 1
        if score > 0:
            scored.append((score, name))

    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    for _, name in scored:
        if name not in chosen:
            chosen.append(name)
        if len(chosen) >= limit:
            break
    return chosen


# Key analytical columns always kept in compact schema context so context stays ~3-4KB (fast & accurate for Qwen 7B)
KEY_COL_HINT = re.compile(
    r"(CUST|CIF|BRANCH|BRN|ACC_NUM|LON_ACC|CCY|CURRENCY|SEGMENT|EXEC_DATE|CALENDAR|STATUS|STAT|"
    r"DORMANT|FROZEN|BAL_LCY|AMOUNT|OUTSTANDING|ARR|OD_DAYS|DIS_AMT|FINANCED|LIMIT|CHANNEL|"
    r"CATEGORY|DIRECTION|GL_CODE|PRODUCT|TYPE|OPEN_DATE|BOOKED|PAID|DRCR|FEE|INT)",
    re.I,
)


def format_schema_context(tables: list[str]) -> str:
    snap = _load_snapshot()
    cols: dict[str, list[dict[str, str]]] = snap.get("columns", {})
    lines: list[str] = [f"Oracle Schema: {snap.get('schema', 'ADWHS')} (read-only Oracle SQL)"]
    for tbl in tables[:5]:
        col_list = cols.get(tbl, [])
        if not col_list:
            continue
        focused = [c for c in col_list if KEY_COL_HINT.search(c["name"])][:32]
        if len(focused) < 12:
            focused = col_list[:24]
        rendered = ", ".join(f"{c['name']}:{c['type']}" for c in focused)
        lines.append(f"- {tbl}({rendered})")
    return "\n".join(lines)


def _strip_string_literals(sql: str) -> str:
    return re.sub(r"'(?:''|[^'])*'", "''", sql)


def validate_readonly_sql(sql: str, allowed_tables: set[str] | None = None, max_rows: int = 50) -> str:
    """Strictly validate that SQL is a single read-only Oracle SELECT/WITH query over allowlisted tables."""
    if not isinstance(sql, str):
        raise ValueError("SQL must be a string.")
    cleaned = sql.strip()
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if not cleaned:
        raise ValueError("SQL query is empty.")
    if ";" in _strip_string_literals(cleaned):
        raise ValueError("Multiple SQL statements are not allowed.")
    if COMMENT_PATTERN.search(_strip_string_literals(cleaned)):
        raise ValueError("SQL comments are not allowed.")

    no_literals = _strip_string_literals(cleaned)
    upper = no_literals.upper().strip()
    if not (upper.startswith("SELECT ") or upper.startswith("WITH ")):
        raise ValueError("Only read-only SELECT or WITH queries are permitted.")
    if FORBIDDEN_SQL_PATTERNS.search(no_literals):
        raise ValueError("Mutating, DDL, PL/SQL, or privileged Oracle tokens are blocked.")

    # Extract CTE names so we don't reject them as unknown tables
    cte_names = {
        match.group(1).upper()
        for match in re.finditer(r"(?:\bWITH\b|,)\s*([A-Za-z][A-Za-z0-9_$]*)\s+AS\s*\(", no_literals, re.I)
    }

    # Verify every FROM / JOIN table reference (including double-quoted identifiers like "SYS"."USER$")
    # exists strictly in the ADWHS allowlist or DUAL.
    allowed = allowed_tables if allowed_tables is not None else allowed_objects()
    if allowed:
        table_refs = re.findall(
            r'\b(?:FROM|JOIN)\s+("?[A-Za-z][A-Za-z0-9_$.]*"?(?:\."?[A-Za-z][A-Za-z0-9_$]*"?)?)',
            no_literals,
            re.I,
        )
        for raw_ref in table_refs:
            ref = raw_ref.replace('"', "").upper()
            if ref.startswith("ADWHS."):
                bare = ref.split(".", 1)[1]
            elif "." in ref:
                raise ValueError(f"Cross-schema reference '{raw_ref}' is blocked.")
            else:
                bare = ref
            if bare in {"DUAL"} or bare in cte_names:
                continue
            if bare not in allowed:
                raise ValueError(f"Table or view '{bare}' is not in the discovered schema allowlist.")

    # Enforce row cap on Oracle queries
    if not re.search(r"\bFETCH\s+(?:FIRST|NEXT)\s+\d+\s+ROWS?\b", upper) and not re.search(r"\bROWNUM\s*<=?\s*\d+", upper):
        cleaned = f"{cleaned} FETCH FIRST {int(max_rows)} ROWS ONLY"
    return cleaned
