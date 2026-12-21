"""Compose rich, grounded ChatGPT-style banking answers anchored strictly to verified Oracle results."""

from __future__ import annotations

import json
import re
from typing import Any

from app.config import settings
from app.services.model_service import generate_with_qwen
from app.services.oracle_intelligence import schema_summary

LABEL_COLUMNS = (
    "branch_name", "branch_code", "business_segment", "account_status", "product",
    "category", "metric", "month_start", "exec_date", "transaction_date", "report_date",
    "access_channel", "currency", "ccy_code",
)
QUANTITY_COUNTS = {
    "transactions", "transaction_count", "account_count", "loan_accounts",
    "loans_financed", "new_customers", "count",
}
TAGS = ("[FACT_A]", "[FACT_B]", "[FACT_C]", "[FACT_D]")


def _label(key: str) -> str:
    return key.replace("_lcy", "").replace("_pct", "").replace("_", " ")


def _quantity(key: str, value: Any, row: dict[str, Any]) -> str:
    if isinstance(value, str):
        return value
    if not isinstance(value, (int, float)):
        return str(value)
    amount = f"{value:,.2f}" if isinstance(value, float) else f"{value:,}"
    if key.endswith("_pct") or "percent" in key or "ratio" in key or row.get("unit") == "%":
        return amount + "%"
    if key.endswith("_lcy") or row.get("unit") == "LCY":
        return "MWK " + amount
    if row.get("currency") and key not in QUANTITY_COUNTS:
        return f"{row['currency']} {amount}"
    return amount


def _fact(dataset: dict[str, Any], prompt: str) -> str:
    title = dataset["title"]
    rows = dataset.get("rows", [])
    if not rows:
        reason = dataset.get("message")
        if reason:
            return f"{title}: {reason}"
        return f"Oracle returned no rows for {title.lower()} as of {dataset.get('as_of_date', 'the selected date')}."

    if dataset.get("tool") == "CFO_GL_SUMMARY":
        requested = {
            label: pattern for label, pattern in (
                ("net interest margin", r"\b(nim|net interest margin)\b"),
                ("return on equity", r"\b(roe|return on equity)\b"),
                ("return on assets", r"\b(roa|return on assets)\b"),
            ) if re.search(pattern, prompt, re.I)
        }
        if requested:
            by_name = {str(row.get("metric", "")).lower(): row for row in rows}
            sentences = []
            for label in requested:
                datum = by_name.get(label, {})
                value = datum.get("metric_value")
                if value is None:
                    sentences.append(f"The mapped GL report has no {label} value for {dataset['as_of_date']}.")
                else:
                    sentences.append(
                        f"As of {dataset['as_of_date']}, {label} was {_quantity('metric_value', value, datum)}."
                    )
            return " ".join(sentences)

    if dataset.get("tool") == "CEO_YOY_PNL":
        periods: dict[str, dict[str, float]] = {}
        for row in rows:
            if type(row.get("amount_lcy")) in (int, float):
                periods.setdefault(str(row["exec_date"])[:10], {})[str(row["category"])] = float(row["amount_lcy"])
        if len(periods) == 2:
            first, last = sorted(periods)
            if periods[first].keys() == periods[last].keys():
                earlier = sum(periods[first].values())
                later = sum(periods[last].values())
                change = later - earlier
                return (
                    f"The mapped P&L moved from MWK {earlier:,.2f} on {first} to MWK {later:,.2f} on "
                    f"{last}, a change of MWK {change:+,.2f}."
                )

    row = rows[0]
    if dataset.get("tool") == "TOTAL_ASSETS + TOTAL_LIABILITIES":
        pairs = [
            f"{_label(key)} was MWK {value:,.2f}"
            for key, value in row.items() if value is not None
        ]
        return "As of " + dataset["as_of_date"] + ", " + ", ".join(pairs) + "."

    subject = next((row[key] for key in LABEL_COLUMNS if row.get(key) is not None), None)
    measurements = [
        (key, val)
        for key, val in row.items()
        if type(val) in (int, float) and key not in LABEL_COLUMNS and key not in {"year", "month", "exposure_rank"}
    ]
    if measurements:
        values = ", ".join(
            f"{_label(key)} of {_quantity(key, val, row)}" for key, val in measurements[:3]
        )
        if subject:
            return f"In {title.lower()}, {str(subject).split('T00:00:00')[0]} shows {values}."
        return f"For {title.lower()}, the first Oracle row shows {values}."
    count = f"{len(rows)} {'record' if len(rows) == 1 else 'records'}"
    return f"I found {count} for {title.lower()} and opened them in the widget."


def _allocate_token_budget(
    prompt: str,
    dataset_count: int = 0,
    *,
    is_open_ended: bool = False,
) -> tuple[int, float, int]:
    """Dynamically allocate (max_tokens, timeout_s, max_sample_rows) based on question complexity."""
    lower = prompt.lower().strip()
    words = len(lower.split())
    deep_intent = bool(
        re.search(
            r"\b(eligible|eligibility|credit\s+score|qualify|underwrit|explain|why|how\s+does|how\s+should|"
            r"how\s+is|recommend|advise|compare|difference|risk|strategy|analy[sz]e|assessment|summary|briefing)\b",
            lower,
        )
    )

    # Bulk dashboard load ("show me all the widgets"): skip bloated essays, synthesize fast & crisp.
    if dataset_count >= 5 and not deep_intent:
        return 0, 0.0, 0
    if deep_intent or is_open_ended or ("?" in prompt and words >= 8):
        return 380, 42.0, 8
    if dataset_count >= 2 or words >= 10:
        return 220, 28.0, 6
    if dataset_count == 1:
        return 130, 18.0, 6
    return 180, 22.0, 0


def _summarize_dataset_for_llm(wid: str, dataset: dict[str, Any], max_rows: int = 8) -> dict[str, Any]:
    rows = dataset.get("rows", [])
    compact_rows = rows[:max_rows]
    totals: dict[str, float] = {}
    if rows:
        numeric_keys = [
            k for k in rows[0]
            if k not in {"year", "month", "exposure_rank", "cif_no", "cust_no", "branch_code"}
            and all(isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool) for r in rows if r.get(k) is not None)
            and any(r.get(k) is not None for r in rows)
        ]
        for k in numeric_keys[:5]:
            if not re.search(r"(pct|ratio|percent|rate|avg|average)", k, re.I):
                totals[f"sum_{k}"] = round(sum(float(r[k]) for r in rows if isinstance(r.get(k), (int, float))), 2)
    return {
        "widget_id": wid,
        "title": dataset.get("title"),
        "scope": dataset.get("scope"),
        "as_of_date": dataset.get("as_of_date"),
        "source": dataset.get("source"),
        "row_count": len(rows),
        "totals": totals,
        "sample_rows": compact_rows,
        "message": dataset.get("message"),
    }


def _prose_model() -> str:
    """Never use a tiny router-only fine-tune to generate conversational prose answers."""
    if "router" in settings.llm_model.lower():
        return settings.llm_answer_model if "router" not in settings.llm_answer_model.lower() else "qwen2.5:7b"
    return settings.llm_model


def conversational_reply(
    prompt: str,
    datasets: dict[str, dict[str, Any]],
    *,
    history: list[dict[str, str]] | None = None,
    ui_actions: list[dict[str, Any]] | None = None,
    dashboard_id: str = "customer-360",
    customer_context: dict[str, Any] | None = None,
) -> tuple[str, bool]:
    """Produce a grounded, human-like ChatGPT-style answer over live Oracle datasets."""
    facts = [_fact(dataset, prompt) for dataset in datasets.values()]
    fallback = " ".join(facts) if facts else ""
    if not facts or not prompt.strip():
        return fallback, False

    max_tokens, timeout_s, max_rows = _allocate_token_budget(prompt, len(datasets))
    # For bulk "show all" loads (>= 5 widgets without an analytical question), return an instant
    # verified Python summary (< 5ms) instead of wasting 650 Qwen tokens listing every row.
    if max_tokens == 0:
        ready = [ds for ds in datasets.values() if ds.get("rows")]
        empty_cnt = len(datasets) - len(ready)
        highlights = " ".join(_fact(ds, prompt) for ds in ready[:3])
        note = (
            f"Opened all {len(datasets)} widgets on the board ({len(ready)} with live Oracle data"
            + (f", {empty_cnt} empty on this date" if empty_cnt else "")
            + ")."
        )
        if ui_actions:
            note += " " + format_ui_action_summary(ui_actions)
        if highlights:
            note += " " + highlights
        note += " Ask about any specific metric, comparison, or eligibility question for a detailed breakdown."
        return note, False

    grounding = dict(zip(TAGS, facts, strict=False))
    safe_prompt = re.sub(r"\b\d{5,}\b|[^\s@]+@[^\s@]+", "[identifier]", prompt[:900])

    # Support strict [FACT_A] JSON tests / legacy mock harnesses seamlessly
    packets = [_summarize_dataset_for_llm(wid, ds, max_rows=max_rows) for wid, ds in list(datasets.items())[:6]]
    action_note = ""
    if ui_actions:
        action_note = "UI actions applied: " + "; ".join(a.get("label", a.get("type", "updated")) for a in ui_actions)

    system_prompt = (
        "You are an expert senior banking intelligence assistant inside Customer 360. "
        "Respond directly to the user's question in natural, concise plain-text paragraphs "
        "(like ChatGPT) — scaled to the question complexity. Do NOT use markdown headings (###), "
        "bold asterisks (**), bullet markdown, or code blocks.\n"
        "Strict accuracy rules:\n"
        "- Local currency is MWK (Malawian Kwacha). Never substitute $ or USD unless the data row explicitly says USD.\n"
        "- Ground EVERY numeric figure strictly in the verified Oracle data packets provided below.\n"
        "- NEVER invent credit scores, bureau scores, interest rates, approval decisions, or unseen numbers.\n"
        "- If asked about loan eligibility or risk, analyze verified figures (balances, arrears, risk rating, cash flow) "
        "and note that formal credit underwriting and bureau verification are required for final approval.\n"
        "- If a metric returned 0 rows, state that briefly.\n"
        "- Mention any UI actions applied if present."
    )
    user_payload = json.dumps(
        {
            "dashboard": dashboard_id,
            "question": safe_prompt,
            "ui_actions_applied": action_note or None,
            "customer_snapshot": customer_context or None,
            "verified_oracle_data": packets,
            "key_facts": grounding,
        },
        ensure_ascii=False,
        default=str,
    )

    primary_model = _prose_model()
    raw = generate_with_qwen(
        system_prompt,
        user_payload,
        model=primary_model,
        max_tokens=max_tokens,
        timeout=timeout_s,
        json_mode=False,
        temperature=0.2,
        history=history,
    )

    if not raw:
        raw = generate_with_qwen(
            system_prompt,
            user_payload,
            model=settings.llm_answer_model if primary_model != settings.llm_answer_model else "qwen2.5:3b",
            max_tokens=min(max_tokens, 260),
            timeout=20.0,
            json_mode=False,
            temperature=0.2,
            history=history,
        )

    if not raw:
        return fallback, False

    text = raw.strip()

    # If a caller/test returned the legacy {"reply": "... [FACT_A] ..."} JSON format, handle it strictly
    if text.startswith("{") and '"reply"' in text:
        try:
            reply = json.loads(text).get("reply")
        except (AttributeError, ValueError):
            return fallback, False
        if not isinstance(reply, str) or len(reply) > 1200 or any(reply.count(tag) != 1 for tag in grounding):
            return fallback, False
        framing = re.sub(r"\[FACT_[A-D]\][.!]?", "", reply).strip()
        if not framing or re.search(r"\d|[\[\]<>$%]|https?://", framing):
            return fallback, False
        expanded = re.sub(r"\[FACT_[A-D]\][.!]?", lambda match: grounding.get(match[0].rstrip(".!"), ""), reply)
        return expanded.strip(), True

    # Strip accidental markdown formatting so plain-text chat renders cleanly
    text = re.sub(r"```[\s\S]*?```", "", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.M)
    text = text.replace("**", "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text or len(text) < 12:
        return fallback, False

    return text, True


def open_ended_banking_reply(
    prompt: str,
    dashboard_id: str,
    cif: str,
    as_of_date: str,
    *,
    history: list[dict[str, str]] | None = None,
    customer_context: dict[str, Any] | None = None,
    schema_context: str = "",
) -> tuple[str, bool]:
    """Answer any general, conceptual, schema-level, or follow-up banking question cleanly."""
    snap_info = schema_summary()
    safe_prompt = re.sub(r"\b\d{6,}\b|[^\s@]+@[^\s@]+", "[identifier]", prompt[:1000])
    context_obj: dict[str, Any] = {
        "dashboard": dashboard_id,
        "as_of_date": as_of_date,
        "oracle_schema": {
            "schema": snap_info["schema"],
            "total_tables": snap_info["table_count"],
            "total_views": snap_info["view_count"],
            "core_objects": [o["name"] for o in snap_info["core_objects"][:14]],
        },
        "customer_snapshot": customer_context or None,
    }
    if schema_context:
        context_obj["relevant_tables"] = schema_context[:2000]

    system_prompt = (
        "You are an intelligent, conversational banking analyst embedded in the Customer 360 Oracle intelligence platform. "
        "You can explain banking concepts (NPL, NIM, ROE, ROA, CIR, Basel, KYC, CASA, ECL, underwriting), summarize the "
        "connected Oracle ADWHS database schema, answer follow-up questions using conversation history, and advise users on "
        "what analytics or charts to open next.\n"
        "Respond in crisp, natural ChatGPT-style paragraphs (1–3 paragraphs). No markdown code fences or headings.\n"
        "Strict honesty rule: NEVER fabricate live customer balances, credit scores, interest rates, or SQL output rows. "
        "If live data wasn't fetched for a specific number, explain clearly what you know conceptually or from the snapshot "
        "and invite the user to ask for the specific metric or chart."
    )
    max_tokens, timeout_s, _ = _allocate_token_budget(prompt, 0, is_open_ended=True)
    primary_model = _prose_model()
    raw = generate_with_qwen(
        system_prompt,
        json.dumps({"question": safe_prompt, "context": context_obj}, ensure_ascii=False, default=str),
        model=primary_model,
        max_tokens=max_tokens,
        timeout=timeout_s,
        json_mode=False,
        temperature=0.25,
        history=history,
    )
    if not raw:
        raw = generate_with_qwen(
            system_prompt,
            json.dumps({"question": safe_prompt, "context": context_obj}, ensure_ascii=False, default=str),
            model=settings.llm_answer_model if primary_model != settings.llm_answer_model else "qwen2.5:3b",
            max_tokens=min(max_tokens, 260),
            timeout=20.0,
            json_mode=False,
            temperature=0.25,
            history=history,
        )
    if raw and raw.strip():
        cleaned = re.sub(r"```[\s\S]*?```", "", raw.strip())
        cleaned = re.sub(r"^#{1,6}\s*", "", cleaned, flags=re.M).replace("**", "").strip()
        if cleaned:
            return cleaned, True

    return (
        f"I'm connected to the {snap_info['schema']} banking schema ({snap_info['table_count']} tables and "
        f"{snap_info['view_count']} views), but the local language model did not respond in time. "
        "Try asking for a specific metric (for example accounts, loans, revenue, NPL, branch profitability, or 'show everything') "
        "or a customization like 'color the loan chart red'."
    ), False


def format_ui_action_summary(actions: list[dict[str, Any]]) -> str:
    if not actions:
        return ""
    labels = [a.get("label") or a.get("type", "Updated view") for a in actions]
    if len(labels) == 1:
        return f"Done — {labels[0]}. Ask anytime to adjust colors, switch chart types, or reset to monochrome."
    joined = "; ".join(labels[:-1]) + f", and {labels[-1]}"
    return f"Done — {joined}. Everything else remains monochrome until you customize it."
