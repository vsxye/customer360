"""Nearest-context repeating-token matcher, Situation Report dataset cache, and auto-widget builder.

Enables short follow-ups ("can u show me?", "widgets please?", "show the charts?", "build stuff")
to resolve the most salient repeating tokens and nearest context across recent turns, the user's
last Situation-to-Query live Oracle report, active CIF context, and approved banking widgets.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

_STATE_DIR = Path(os.environ.get("EMAIL_OUTBOX_DIR", "/app/data/email_outbox")) / "last_situation"

_STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "if", "then", "else", "of", "in", "on", "at", "to", "for",
    "with", "by", "from", "as", "is", "are", "was", "were", "be", "been", "being", "have", "has",
    "had", "do", "does", "did", "can", "could", "would", "should", "will", "shall", "may", "might",
    "must", "i", "me", "my", "mine", "we", "us", "our", "you", "u", "ur", "your", "yours", "they",
    "them", "their", "it", "its", "this", "that", "these", "those", "here", "there", "where", "when",
    "what", "which", "who", "how", "why", "please", "pls", "plz", "bro", "hey", "hi", "hello",
    "show", "display", "view", "see", "let", "give", "get", "pull", "put", "build", "make", "create",
    "draw", "plot", "render", "open", "load", "visualize", "visualise", "stuff", "thing", "things",
    "widget", "widgets", "chart", "charts", "graph", "graphs", "visual", "visuals", "canvas",
    "dashboard", "report", "reports", "data", "info", "details", "all", "some", "any", "more",
    "about", "into", "over", "also", "just", "now", "like", "want", "need", "ok", "okay", "yes",
    "no", "not", "live", "oracle", "bank", "banking", "mwk", "usd",
})

_VISUAL_FOLLOWUP_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:can|could|would|will)\s+(?:you|u)\s+(?:please\s+)?(?:show|display|build|make|plot|draw|visualize|visualise|render|put)\b"
    r"|\bwidgets?\s+(?:please|pls|plz|now|bro)\b"
    r"|\b(?:show|display|build|make|open|load|give|get|put|pull|add|render|plot)\s+(?:me\s+)?(?:the\s+|some\s+|those\s+|these\s+|my\s+|that\s+|it\s+|a\s+)?(?:widgets?|charts?|graphs?|plots?|visuals?|visualizations?|canvas|bars?|lines?|donuts?|pies?)\b"
    r"|\b(?:charts?|graphs?|plots?|visuals?|widgets?)\s*(?:please|pls|plz|\?|$)"
    r"|\b(?:show|let\s+me\s+see)\s+(?:me\s+)?(?:it|that|this|them|those|results?|data)?\s*(?:please|pls|now|bro|\?|$)"
    r"|\b(?:build|make|put)\s+(?:some\s+)?(?:stuff|charts?|widgets?|graphs?|it|that)\b"
    r"|\b(?:put|pin|send)\s+(?:it|that|this|them)\s+(?:on|to)\s+(?:the\s+)?canvas\b"
    r"|\b(?:as|in)\s+a\s+(?:bar|line|pie|donut|horizontal|stacked|table)\s*(?:chart|graph|view|widget)?\b"
    r"|\b(?:visualize|visualise|chart\s+it|plot\s+it|graph\s+it)\b"
    r")"
)

_WIDGET_KEYWORDS: dict[str, tuple[str, set[str]]] = {
    # Customer 360
    "c360-accounts": ("customer-360", {"account", "accounts", "balance", "balances", "casa", "deposit", "deposits", "savings", "checking"}),
    "c360-month-end": ("customer-360", {"month", "end", "monthly", "balance", "balances", "trend", "history"}),
    "c360-loan-position": ("customer-360", {"loan", "loans", "position", "outstanding", "principal", "emi", "credit"}),
    "c360-loan-repayment": ("customer-360", {"repayment", "repayments", "installment", "emi", "paid", "schedule", "loan"}),
    "c360-revenue": ("customer-360", {"revenue", "fee", "fees", "commission", "income", "contribution"}),
    "c360-products": ("customer-360", {"product", "products", "held", "holding", "holdings", "cross"}),
    "c360-last-30": ("customer-360", {"30", "day", "days", "cash", "flow", "cashflow", "recent", "inflow", "outflow"}),
    "c360-txn-volume": ("customer-360", {"monthly", "cash", "flow", "cashflow", "transaction", "transactions", "volume", "txn"}),
    "c360-digital-channels": ("customer-360", {"channel", "channels", "digital", "mobile", "atm", "pos", "ussd"}),
    "c360-profile": ("customer-360", {"profile", "segment", "kyc", "customer", "cif"}),
    "c360-net-position": ("customer-360", {"net", "position", "exposure", "summary"}),
    "c360-delinquency": ("customer-360", {"delinquency", "delinquent", "overdue", "arrears", "dpd", "past", "due"}),
    "c360-credit-history": ("customer-360", {"credit", "history", "recorded", "loan", "loans"}),
    "c360-cross-border": ("customer-360", {"cross", "border", "swift", "international", "fx", "transfer", "transfers"}),
    "c360-credit-utilisation": ("customer-360", {"utilisation", "utilization", "limit", "used", "headroom", "credit"}),
    # CEO
    "ceo-yoy-pnl": ("ceo", {"yoy", "year", "profit", "loss", "pnl", "earnings", "net", "ceo"}),
    "ceo-cost-income": ("ceo", {"cost", "cir", "efficiency", "income", "ratio", "opex", "ceo"}),
    "ceo-top-branches": ("ceo", {"top", "best", "fee", "fees", "commission", "branch", "branches", "ceo"}),
    "ceo-bottom-branches": ("ceo", {"bottom", "worst", "lowest", "fee", "fees", "commission", "branch", "branches"}),
    "ceo-npl-segment": ("ceo", {"npl", "segment", "segments", "ratio", "nonperforming", "impaired", "ceo"}),
    "ceo-large-exposure": ("ceo", {"large", "exposure", "exposures", "concentration", "big", "loan", "loans"}),
    # CFO
    "cfo-mtd-pnl": ("cfo", {"mtd", "month", "profit", "loss", "pnl", "movement", "cfo"}),
    "cfo-income-mix": ("cfo", {"revenue", "fee", "composition", "mix", "income", "interest", "cfo"}),
    "cfo-branch-profit": ("cfo", {"branch", "branches", "profitability", "profit", "margin", "cfo"}),
    "cfo-gl-summary": ("cfo", {"gl", "ledger", "kpi", "category", "expense", "interest", "cfo"}),
    # RM
    "rm-all-performance": ("rm", {"rm", "relationship", "manager", "managers", "performance", "portfolio", "andrew", "zainga"}),
    "rm-best-by-branch": ("rm", {"rm", "top", "best", "branch", "branches", "deposit", "deposits"}),
    "rm-account-stats": ("rm", {"rm", "account", "accounts", "stat", "stats", "statistics", "manager"}),
    "rm-deposit-trend": ("rm", {"rm", "deposit", "deposits", "trend", "historical"}),
    "rm-loan-trend": ("rm", {"rm", "hni", "loan", "loans", "trend", "portfolio"}),
    "rm-loan-repayment": ("rm", {"rm", "loan", "repayment", "repayments", "trend"}),
    # Head of Business
    "hob-revenue-kpis": ("head-of-business", {"hob", "head", "business", "revenue", "net", "interest", "kpi"}),
    "hob-deposit-trend": ("head-of-business", {"hni", "deposit", "deposits", "trend", "business"}),
    "hob-active-loans": ("head-of-business", {"active", "loan", "loans", "repayment", "repayments", "business"}),
    # Marketing
    "mkt-customer-growth": ("marketing", {"marketing", "retail", "customer", "customers", "growth", "new", "onboard", "onboarding"}),
    "mkt-deposit-mix": ("marketing", {"marketing", "retail", "deposit", "deposits", "mix", "share", "product"}),
    "mkt-retail-status": ("marketing", {"marketing", "retail", "active", "dormant", "status", "account", "accounts"}),
    "mkt-deposit-growth": ("marketing", {"marketing", "retail", "deposit", "growth", "trend"}),
    "mkt-dormant-by-branch": ("marketing", {"dormant", "inactive", "sleepy", "branch", "branches", "retail"}),
    "mkt-dormant-accounts": ("marketing", {"dormant", "inactive", "account", "accounts", "list"}),
    # Credit
    "crd-npl-branch": ("credit", {"npl", "branch", "branches", "ratio", "credit", "risk", "impaired", "default"}),
    "crd-arrears-branch": ("credit", {"arrear", "arrears", "overdue", "delinquent", "branch", "branches", "credit"}),
    "crd-loans-branch": ("credit", {"loan", "loans", "financed", "disbursed", "active", "count", "currency", "branch", "branches", "credit"}),
    # Agency / Branch
    "agb-top-inflow": ("agency-banking", {"top", "inflow", "inflows", "credit", "deposit", "branch", "branches", "agency"}),
    "agb-branch-deposits": ("agency-banking", {"branch", "branches", "deposit", "deposits", "ranking", "rank", "lilongwe", "blantyre", "mzuzu", "agency"}),
    "agb-inflow-by-account-currency": ("agency-banking", {"inflow", "currency", "ccy", "account", "branch", "branches", "agency"}),
}

_ID_COL_RE = re.compile(r"(?:^|_)(?:id|cif|code|acc_no|ac_no|account_no|num|number|rn|row_num|year)(?:$|_)", re.I)
_DATE_COL_RE = re.compile(r"(?:date|month|period|day|quarter|year|week|dt)", re.I)


def _user_file(username: str) -> Path:
    digest = hashlib.sha256((username or "staff").strip().lower().encode("utf-8")).hexdigest()[:24]
    return _STATE_DIR / f"{digest}.json"


def _json_safe(val: Any) -> Any:
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime,)):
        return val.isoformat()
    if isinstance(val, (int, float, bool, str)) or val is None:
        return val
    return str(val)


def _coerce_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, str):
        s = val.strip().replace(",", "")
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None
    return None


def is_visual_followup(prompt: str) -> bool:
    """Return True when the user asks to show/build widgets, charts, or graphs."""
    return bool(_VISUAL_FOLLOWUP_RE.search((prompt or "").strip()))


def extract_preferred_view(prompt: str) -> str | None:
    low = (prompt or "").lower()
    if re.search(r"\b(?:donut|doughnut|pie)\b", low):
        return "donut"
    if re.search(r"\b(?:horizontal)\b", low):
        return "horizontal-bar"
    if re.search(r"\b(?:stacked)\b", low):
        return "stacked-bar"
    if re.search(r"\b(?:line|trend)\b", low):
        return "line"
    if re.search(r"\b(?:table|tabular|raw\s+rows|spreadsheet)\b", low):
        return "table"
    if re.search(r"\b(?:bar|column|histogram)\b", low):
        return "bar"
    return None


def build_situation_widget(
    *,
    title: str,
    rows: list[dict[str, Any]],
    as_of_date: str,
    sql: str = "",
    situation: str = "",
    preferred_view: str | None = None,
    widget_id: str | None = None,
) -> dict[str, Any]:
    """Turn arbitrary live Oracle rows into a Workspace-compatible Dataset + chart metadata."""
    clean_rows: list[dict[str, Any]] = []
    for raw in rows[:60]:
        if isinstance(raw, dict):
            clean_rows.append({str(k): _json_safe(v) for k, v in raw.items()})

    cols = list(clean_rows[0].keys()) if clean_rows else []
    numeric_cols: list[str] = []
    label_cols: list[str] = []
    for c in cols:
        vals = [r.get(c) for r in clean_rows if r.get(c) is not None]
        if not vals:
            continue
        parsed = [_coerce_float(v) for v in vals]
        if all(p is not None for p in parsed):
            numeric_cols.append(c)
        else:
            label_cols.append(c)

    # Prefer non-ID numeric columns as chart measures
    measure_cols = [c for c in numeric_cols if not _ID_COL_RE.search(c)] or numeric_cols[:2]
    primary_measure = measure_cols[0] if measure_cols else None
    label_key = label_cols[0] if label_cols else (cols[0] if cols else "")

    # Auto-select the cleanest chart type for the data shape
    auto_view = "table"
    if clean_rows and primary_measure and label_key:
        if len(clean_rows) == 1:
            auto_view = "bar" if len(measure_cols) > 1 else "table"
        elif _DATE_COL_RE.search(label_key) and len(clean_rows) >= 3:
            auto_view = "line"
        elif len(clean_rows) <= 5 and len(measure_cols) == 1:
            auto_view = "donut"
        elif any(len(str(r.get(label_key) or "")) > 12 for r in clean_rows[:8]) and len(clean_rows) <= 20:
            auto_view = "horizontal-bar"
        else:
            auto_view = "bar"

    chosen_view = preferred_view or auto_view
    # Normalize numeric columns inside clean_rows so frontend makeChart plots them accurately
    for r in clean_rows:
        for mc in measure_cols:
            coerced = _coerce_float(r.get(mc))
            if coerced is not None:
                r[mc] = coerced

    wid = widget_id or f"sit-{uuid.uuid4().hex[:10]}"
    dataset = {
        "id": wid,
        "metric_id": wid,
        "title": (title or "Live Oracle Analysis")[:80],
        "tool": "situation-report",
        "description": (situation or "Verified read-only live Oracle situation query.")[:240],
        "scope": "Bank-wide",
        "as_of_date": as_of_date,
        "source": "oracle-thin",
        "scope_note": "Verified read-only live Oracle query via mcp-gateway (Situation -> Query & Report).",
        "rows": clean_rows,
        "row_limit": 60,
        "primary_measure": primary_measure,
        "view": chosen_view,
        "is_custom": True,
        "view_prompt": (situation or title)[:240],
    }

    labels = [str(r.get(label_key) if r.get(label_key) is not None else "-") for r in clean_rows[:25]]
    series = [
        {
            "name": mc.replace("_", " ").title(),
            "color": ["#f97316", "#2563eb", "#10b981", "#8b5cf6"][idx % 4],
            "data": [float(_coerce_float(r.get(mc)) or 0.0) for r in clean_rows[:25]],
        }
        for idx, mc in enumerate(measure_cols[:3])
    ]
    widget_config = {
        "id": wid,
        "title": dataset["title"],
        "chartType": chosen_view if chosen_view != "table" else "bar",
        "labels": labels,
        "series": series,
        "valueUnit": "",
    }
    return {
        "widget_id": wid,
        "dataset": dataset,
        "widget": widget_config,
        "chart_type": chosen_view,
        "sql": sql,
        "measure_cols": measure_cols,
        "label_key": label_key,
    }


def save_last_situation(username: str, payload: dict[str, Any]) -> None:
    try:
        _STATE_DIR.mkdir(parents=True, exist_ok=True)
        path = _user_file(username)
        tmp = path.with_suffix(".tmp")
        stored = {
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "title": str(payload.get("title") or "")[:80],
            "situation": str(payload.get("situation") or "")[:600],
            "sql": str(payload.get("sql") or "")[:1800],
            "as_of_date": str(payload.get("as_of_date") or "2025-12-31"),
            "widget_id": str(payload.get("widget_id") or ""),
            "dataset": payload.get("dataset"),
            "widget": payload.get("widget"),
            "narrative": str(payload.get("narrative") or "")[:1200],
        }
        tmp.write_text(json.dumps(stored, default=str), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass


def load_last_situation(username: str) -> dict[str, Any] | None:
    try:
        path = _user_file(username)
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("dataset"), dict):
            return data
    except Exception:
        return None
    return None


def _tokenize(text: str) -> list[str]:
    raw = re.findall(r"[a-z0-9]{2,}", (text or "").lower())
    return [t for t in raw if t not in _STOPWORDS and not (t.isdigit() and len(t) >= 5)]


def extract_weighted_tokens(prompt: str, conversation_history: list[dict[str, str]] | None) -> tuple[Counter[str], list[tuple[str, float]]]:
    """Compute weighted repeating tokens across current prompt + recent turns."""
    weights: Counter[str] = Counter()
    freq: Counter[str] = Counter()

    cur = _tokenize(prompt)
    for t in cur:
        weights[t] += 3.0
        freq[t] += 1

    history = (conversation_history or [])[-10:]
    for idx, turn in enumerate(reversed(history)):
        text = str(turn.get("content") or "")
        # Ignore huge boilerplate disclaimers
        text = text.split("Source:")[0][:500]
        turn_w = 2.0 if idx < 2 else (1.3 if idx < 5 else 0.9)
        for t in _tokenize(text):
            weights[t] += turn_w
            freq[t] += 1

    # Reward repeating tokens across turns/prompt (nearest salient topic!)
    boosted: Counter[str] = Counter()
    for tok, w in weights.items():
        n = freq[tok]
        boosted[tok] = round(w * (1.0 + 0.35 * min(n - 1, 6)), 2)

    top = boosted.most_common(10)
    return boosted, top


def resolve_nearest_context(
    *,
    prompt: str,
    conversation_history: list[dict[str, str]] | None,
    last_situation: dict[str, Any] | None,
    allowed_desks: list[str],
    eff_cif: str,
) -> dict[str, Any]:
    """Resolve the best live widget/chart context using weighted repeating tokens."""
    preferred_view = extract_preferred_view(prompt)
    weights, top_tokens = extract_weighted_tokens(prompt, conversation_history)
    allowed_set = set(allowed_desks)

    # 1. Score the user's most recent Situation -> Query & Report live Oracle result
    sit_score = 0.0
    if last_situation and isinstance(last_situation.get("dataset"), dict):
        sit_tokens = set(
            _tokenize(
                " ".join([
                    str(last_situation.get("title") or ""),
                    str(last_situation.get("situation") or ""),
                    str(last_situation.get("sql") or ""),
                ])
            )
        )
        rows = (last_situation["dataset"].get("rows") or [])
        if rows and isinstance(rows[0], dict):
            sit_tokens.update(_tokenize(" ".join(rows[0].keys())))
        overlap = sum(weights[t] for t in sit_tokens if t in weights)
        # Mild recency bias so "show me the widget" right after Tools -> Situation picks it up
        recency_bonus = 0.0
        saved_at = str(last_situation.get("saved_at") or "")
        if saved_at:
            try:
                dt = datetime.fromisoformat(saved_at.replace("Z", "+00:00"))
                age_sec = (datetime.now(timezone.utc) - dt).total_seconds()
                if age_sec < 1800:  # 30 minutes
                    recency_bonus = 4.5 if age_sec < 300 else 2.5
            except Exception:
                pass
        # Explicit mention of "situation" / "query report" / "that report"
        if re.search(r"(?i)\b(?:situation|custom\s+report|query\s+report|that\s+report|last\s+report|generated\s+report)\b", prompt or ""):
            recency_bonus += 6.0
        sit_score = overlap + recency_bonus

    # 2. Score every approved widget by weighted repeating token overlap
    widget_scores: list[tuple[float, str, str]] = []
    for wid, (desk, kws) in _WIDGET_KEYWORDS.items():
        if desk not in allowed_set:
            continue
        if desk == "customer-360" and not eff_cif:
            continue
        score = sum(weights[t] for t in kws if t in weights)
        # Direct phrase bonuses
        if desk == "customer-360" and eff_cif:
            score += 2.2
        if score > 0:
            widget_scores.append((score, desk, wid))
    widget_scores.sort(key=lambda x: (-x[0], x[2]))

    # 3. Choose the winning context
    top_widget_score = widget_scores[0][0] if widget_scores else 0.0
    if last_situation and sit_score >= max(top_widget_score, 2.5):
        return {
            "kind": "situation",
            "desk": "all-scope",
            "widget_ids": [str(last_situation["dataset"].get("id") or "sit-last")],
            "preferred_view": preferred_view,
            "top_tokens": top_tokens[:6],
            "score": round(sit_score, 2),
            "reason": f"Matched latest Situation Report '{last_situation.get('title')}' (score {sit_score:.1f}).",
        }

    # If a CIF is in context and customer-360 tokens lead (or no other desk strongly dominates)
    if eff_cif and "customer-360" in allowed_set:
        c360_hits = [(s, w) for s, d, w in widget_scores if d == "customer-360"]
        non_c360_top = max((s for s, d, _ in widget_scores if d != "customer-360"), default=0.0)
        if not non_c360_top or (c360_hits and c360_hits[0][0] >= non_c360_top):
            picked = [w for _, w in c360_hits[:4]]
            if not picked or re.search(r"(?i)\b(?:all|full|widgets?|charts?|dashboard)\b", prompt or ""):
                return {
                    "kind": "c360",
                    "desk": "customer-360",
                    "widget_ids": picked,
                    "preferred_view": preferred_view,
                    "top_tokens": top_tokens[:6],
                    "score": round(c360_hits[0][0] if c360_hits else 2.2, 2),
                    "reason": f"Matched Customer 360 context for CIF {eff_cif} from repeating tokens.",
                }
            return {
                "kind": "widgets",
                "desk": "customer-360",
                "widget_ids": picked,
                "preferred_view": preferred_view,
                "top_tokens": top_tokens[:6],
                "score": round(c360_hits[0][0], 2),
                "reason": f"Matched {len(picked)} Customer 360 widget(s) for CIF {eff_cif}.",
            }

    if widget_scores:
        best_score = widget_scores[0][0]
        # Take top matching widgets within 60% of the leader (max 4 widgets so canvas stays crisp!)
        chosen = [w for s, _, w in widget_scores if s >= best_score * 0.6][:4]
        best_desk = widget_scores[0][1]
        return {
            "kind": "widgets",
            "desk": best_desk,
            "widget_ids": chosen,
            "preferred_view": preferred_view,
            "top_tokens": top_tokens[:6],
            "score": round(best_score, 2),
            "reason": f"Matched {len(chosen)} live widget(s) from repeating tokens (top desk: {best_desk}).",
        }

    # Final fallback: pick clean bank-wide overview widgets based on allowed desks
    fallback_ids = [
        wid for wid in ("crd-loans-branch", "crd-npl-branch", "ceo-npl-segment", "agb-branch-deposits")
        if _WIDGET_KEYWORDS[wid][0] in allowed_set
    ][:3]
    return {
        "kind": "widgets" if fallback_ids else "clarify",
        "desk": "all-scope",
        "widget_ids": fallback_ids,
        "preferred_view": preferred_view,
        "top_tokens": top_tokens[:6],
        "score": 0.0,
        "reason": "No specific repeating tokens yet; showing top bank-wide live Oracle widgets.",
    }
