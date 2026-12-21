"""Full-schema Oracle intelligence: metadata search, strict read-only SQL validation, and custom widgets."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from app.config import settings
from app.services.model_service import generate_with_qwen
from app.services.oracle_service import execute_readonly_query, is_oracle_configured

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
SENSITIVE_COLUMNS = {
    "per_passport_no", "passport_no", "per_national_id", "national_id",
    "per_mobile_number", "per_e_mail", "hometelephone", "password", "secret", "token",
}
ID_MASK_COLUMNS = {"account_no", "cif_acc_num", "lon_acc_no", "debit_ac_no", "account_number"}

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


def mask_sensitive_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    safe: list[dict[str, Any]] = []
    for row in rows:
        out: dict[str, Any] = {}
        for k, v in row.items():
            lk = k.lower()
            if lk in SENSITIVE_COLUMNS and isinstance(v, str) and len(v) > 4:
                out[k] = f"{'*' * (len(v) - 4)}{v[-4:]}"
            elif lk in ID_MASK_COLUMNS and v is not None and len(str(v)) > 4:
                out[k] = f"••••{str(v)[-4:]}"
            else:
                out[k] = v
        safe.append(out)
    return safe


def infer_widget_view(rows: list[dict[str, Any]], requested_view: str | None = None) -> str:
    if requested_view in {"bar", "line", "donut", "table"}:
        return requested_view
    if not rows or len(rows) > 60:
        return "table"
    cols = list(rows[0].keys())
    num_cols = [c for c in cols if all(isinstance(r.get(c), (int, float)) and not isinstance(r.get(c), bool) for r in rows if r.get(c) is not None)]
    if not num_cols:
        return "table"
    if any(re.search(r"(date|month|year|period)", c, re.I) for c in cols) and len(rows) >= 3:
        return "line"
    if 2 <= len(rows) <= 6 and len(num_cols) == 1 and all((r.get(num_cols[0]) or 0) >= 0 for r in rows):
        return "donut"
    return "bar"


def build_dynamic_widget_dataset(
    widget_id: str,
    title: str,
    rows: list[dict[str, Any]],
    as_of_date: str,
    *,
    description: str = "",
    sql_used: str = "",
    requested_view: str | None = None,
) -> dict[str, Any]:
    safe_rows = mask_sensitive_rows(rows)
    return {
        "id": widget_id,
        "title": title[:90],
        "tool": "DYNAMIC_READONLY_SQL",
        "scope": "database",
        "description": description or "Custom read-only query generated across the live Oracle ADWHS schema.",
        "as_of_date": as_of_date,
        "source": "oracle-thin",
        "rows": safe_rows,
        "row_limit": 50,
        "view": infer_widget_view(safe_rows, requested_view),
        "sql_summary": re.sub(r"\s+", " ", sql_used).strip()[:320] if sql_used else None,
        "is_custom": True,
    }


SQL_GEN_SYSTEM = (
    "You are an expert Oracle SQL analyst working strictly in read-only mode on schema ADWHS.\n"
    "Given the verified table/column schema below and a banking user question, generate ONE safe Oracle SQL SELECT query "
    "that directly answers the question.\n"
    "Strict rules:\n"
    "- Return JSON only with keys: {\"sql\": string, \"title\": string, \"description\": string, \"view\": \"bar\"|\"line\"|\"donut\"|\"table\", \"can_answer\": boolean}.\n"
    "- Use ONLY tables and columns listed in the provided schema. Never invent table or column names.\n"
    "- Write a single SELECT or WITH query only (no semicolons, no comments, no DML/DDL).\n"
    "- Use :cust_no ONLY when the user explicitly says 'this customer', 'their', 'my', or asks about a single customer. "
    "DO NOT filter by :cust_no for bank-wide questions like 'top 5 branches', 'across branches', 'by segment', or 'by currency'.\n"
    "- Use :exec_date ONLY if filtering by the reporting date; prefer TVMAS_CAS_DETAILS (ACC_DORMANT_STAT, ACC_FROZEN_STAT, ACC_BRANCH_CODE, ACC_CURRENT_BAL_LCY, EXEC_DATE) "
    "and TVMAS_CL_DETAILS (BRANCH_CODE, LON_STATUS, OD_DAYS, TOTAL_OUTSTANDING, EXEC_DATE) when available.\n"
    "- If the table stores historical snapshots (EXEC_DATE column), filter EXEC_DATE = :exec_date unless the user asks for trends/history/max date.\n"
    "- Always alias aggregates clearly (e.g. AS account_count, AS total_balance_lcy).\n"
    "- Add FETCH FIRST 25 ROWS ONLY for ranked/list queries.\n"
    "- Do NOT select PER_PASSPORT_NO, PER_NATIONAL_ID, or raw passwords.\n"
    "- If the schema genuinely lacks tables to answer, set can_answer=false and sql=\"\"."
)


def answer_with_dynamic_sql(
    prompt: str,
    cif: str,
    as_of_date: date,
    dashboard_id: str,
    *,
    widget_index: int = 1,
) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """Generate, validate, and execute a safe read-only Oracle query for out-of-scope banking questions."""
    if not is_oracle_configured():
        return None, None, "Oracle is not configured."

    relevant = find_relevant_tables(prompt, limit=4)
    schema_text = format_schema_context(relevant)
    user_payload = (
        f"Active dashboard: {dashboard_id}\n"
        f"Selected CIF bind (:cust_no): '{cif}'\n"
        f"Reporting date bind (:exec_date): DATE '{as_of_date.isoformat()}'\n\n"
        f"{schema_text}\n\n"
        f"User question: {prompt[:600]}"
    )
    sql_model = settings.llm_answer_model if "router" in settings.llm_model.lower() and "router" not in settings.llm_answer_model.lower() else ("qwen2.5:7b" if "router" in settings.llm_model.lower() else settings.llm_model)
    raw = generate_with_qwen(
        SQL_GEN_SYSTEM,
        user_payload,
        model=sql_model,
        max_tokens=420,
        timeout=35.0,
        json_mode=True,
        temperature=0.0,
    )
    if not raw:
        return None, None, "Could not generate a dynamic query right now."

    try:
        parsed = json.loads(raw)
    except ValueError:
        return None, None, "Model returned non-JSON SQL proposal."

    candidate_sql = str(parsed.get("sql") or parsed.get("query") or "").strip()
    if not candidate_sql or parsed.get("can_answer") is False:
        return None, None, None
    # Convert accidental LIMIT N into Oracle FETCH FIRST N ROWS ONLY
    candidate_sql = re.sub(r"\bLIMIT\s+(\d+)\s*;?$", r"FETCH FIRST \1 ROWS ONLY", candidate_sql, flags=re.I)
    try:
        safe_sql = validate_readonly_sql(candidate_sql, allowed_objects(), max_rows=50)
    except ValueError as exc:
        return None, candidate_sql, f"Dynamic SQL blocked by safety validator: {exc}"

    binds: dict[str, Any] = {}
    if re.search(r":cust_no\b", safe_sql, re.I):
        binds["cust_no"] = cif
    if re.search(r":exec_date\b", safe_sql, re.I):
        binds["exec_date"] = as_of_date

    try:
        rows = execute_readonly_query(
            safe_sql,
            params=binds,
            timeout_ms=10000,
            max_rows=50,
            allow_catalog_cte=True,
        )
    except Exception as exc:
        return None, safe_sql, f"Dynamic Oracle query did not execute ({type(exc).__name__})."

    slug = re.sub(r"[^a-z0-9]+", "-", str(parsed.get("title") or "custom-query").lower()).strip("-")[:32]
    wid = f"custom-{slug}-{widget_index}"
    dataset = build_dynamic_widget_dataset(
        wid,
        str(parsed.get("title") or "Custom Oracle Analysis"),
        rows,
        as_of_date.isoformat(),
        description=str(parsed.get("description") or ""),
        sql_used=safe_sql,
        requested_view=str(parsed.get("view") or ""),
    )
    return dataset, safe_sql, None
