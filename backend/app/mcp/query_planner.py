"""Multi-agent prompt builder, live Oracle SQL planner, and verification gate."""

from __future__ import annotations

import json
import re
from typing import Any

from app.agents.specialists import safe_question
from app.config import settings
from app.services.model_service import generate_with_qwen

_RM_NAME_PATTERNS = (
    re.compile(
        r"(?i)(?:tell me about|who is|find|search|lookup|look up|show|details (?:for|of|on)|info (?:for|on|about)|profile (?:for|of)|about)\s+(?:the\s+)?(?:rm|relationship manager|manager)?\s*([A-Za-z][A-Za-z .'-]{1,45})[?.!]*$"
    ),
    re.compile(r"(?i)^(?:rm|relationship manager|manager)\s+([A-Za-z][A-Za-z .'-]{1,45})[?.!]*$"),
)

_STOP_NAMES = {
    "me", "us", "you", "it", "this", "that", "banking", "bank", "loan", "loans",
    "deposit", "deposits", "account", "accounts", "balance", "balances", "npl",
    "nim", "roe", "roa", "cir", "foir", "emi", "branch", "branches", "performance",
    "summary", "report", "reports", "overview", "stats", "statistics", "metrics",
    "ratios", "all", "top", "bottom", "active", "dormant", "retail", "credit",
    "risk", "revenue", "profit", "loss", "income", "fees", "arrears", "delinquency",
    "help", "what", "how", "why", "when", "where", "which", "portfolio", "data",
    "database", "oracle", "customer", "customers", "cif", "manager", "managers",
    "rm", "rms", "everything", "anything", "something", "widgets", "charts",
}


_SQUAD_KEYWORDS: dict[str, tuple[tuple[str, int], ...]] = {
    "customer-360": (
        (r"\bcif\b", 6),
        (r"\baccounts?\s+and\s+balances?\b", 5),
        (r"\b(?:account\s+(?:no|number|id|balance|balances)|my\s+account)\b", 5),
        (r"\bcustomer(?:'s)?\s+(?:profile|loan|deposit|balance|repayment|account|afford|income|position|360)\b", 5),
        (r"\b(?:net\s+position|credit\s+utili[sz]ation|cross[- ]border|transaction\s+channel|cash\s+flow|inflow\s+and\s+outflow)\b", 4),
        (r"\b(?:passport|national\s+id|e-?mail|phone|mobile|date\s+of\s+birth|dob|private\s+profile)\b", 5),
        (r"\b\d{6,14}\b", 5),
        (r"\bcustomer\b", 2),
        (r"\baccounts?\b", 1),
    ),
    "rm": (
        (r"\b(?:rm\s+id|relationship\s+manager|rm\s+portfolio|top\s+rm|best\s+rm|which\s+rm)\b", 6),
        (r"\b(?:[A-Z]{0,3}\d{3}ZKYC\w*)\b", 6),
        (r"\brm\b", 4),
        (r"\bportfolio\b", 2),
        (r"(?i:tell\s+me\s+about|who\s+is|compare)\s+(?:(?i:rm)\s+)?(?!the\b|a\b|an\b|my\b|our\b|this\b|that\b|bank\b|branches\b|branch\b|loans?\b|deposits?\b|accounts?\b|customers?\b|cif\b|npl\b|nim\b|roe\b|roa\b|cir\b|foir\b|emi\b|fees?\b|gl\b|profit\w*|revenue\b|income\b|expense\w*|marketing\b|credit\b|retail\b|dormant\b|arrears?\b|overdue\b|active\b|segment\w*|corporate\b|sme\b|hni\b|top\b|bottom\b|all\b|ceo\b|cfo\b|hob\b|agency\b|how\b|what\b|which\b|why\b|when\b)[A-Za-z][a-z]{2,}(?:\s+[A-Za-z][a-z]{2,})?", 6),
    ),
    "credit": (
        (r"\b(?:non[- ]performing|npl|arrears?|overdue|delinquen\w*|missed\s+sch\w*|default\w*)\b", 5),
        (r"\b(?:foir|emi|afford\w*|repayment\s+capacity|income\s+shock|underwrit\w*|stress\s+test|simulat\w*)\b", 5),
        (r"\b(?:active\s+loans?|loans?\s+financed|credit\s+risk|large\s+exposure|loan\s+position|loan\s+book|loan\s+portfolio)\b", 4),
        (r"\bloans?\b", 3),
        (r"\bcredit\b", 3),
    ),
    "agency-banking": (
        (r"\b(?:agency\s+banking|branch\s+deposit|deposit\s+inflow|inflow\s+by\s+(?:account\s+)?currency|top\s+\d*\s*inflow)\b", 5),
        (r"\b(?:find|search|look\s*up)\s+branch\b", 6),
        (r"\b(?:lilongwe|blantyre|mzuzu|karonga|zomba|mangochi|kasungu|dedza|salima|ginnery\s+corner)\b", 4),
        (r"\b(?:branch(?:es)?|service\s+cent(?:re|er)|bureau|agency)\b", 3),
        (r"\b(?:account\s+currency|acy)\b", 3),
    ),
    "ceo": (
        (r"\b(?:ceo|board|bank[- ]wide|whole\s+bank|across\s+the\s+bank)\b", 5),
        (r"\b(?:cost[- ]to[- ]income|cir\b|yoy\b|year[- ]on[- ]year|segment\s+npl|large\s+exposures?)\b", 5),
        (r"\b(?:top|bottom)\s+\d*\s*(?:fee\s+)?branch(?:es)?\b", 4),
        (r"\b(?:how\s+many|total\s+number\s+of|count\s+of)\s+branches\b", 5),
        (r"\b(?:fees?\s+and\s+commission|concentration|strategy|overall\s+performance)\b", 4),
        (r"\bexecutive\b", 2),
    ),
    "cfo": (
        (r"\b(?:cfo|p\s*&\s*l|pnl|profit\s+and\s+loss|general\s+ledger|gl\s+summary|mtd\s+(?:p\s*&\s*l|pnl|profit|income|expense|revenue|gl))\b", 6),
        (r"\b(?:branch\s+profit\w*|income\s+(?:mix|composition|statement)|expense\w*|net\s+result|cost\s+ratio)\b", 5),
        (r"\b(?:profit\w*|revenue|margin|roa\b|roe\b|nim\b|gl\b|net\s+fees?)\b", 4),
        (r"\b(?:mtd|month[- ]to[- ]date|lcy|local\s+currency)\b", 2),
    ),
    "head-of-business": (
        (r"\b(?:head\s+of\s+business|hob\b|hni\b|high\s+net\s+worth|net\s+interest|business\s+segment)\b", 6),
        (r"\b(?:active\s+loan\s+repayment|corporate|sme\b|commercial|institutional)\b", 4),
        (r"\bsegment\w*\b", 3),
    ),
    "marketing": (
        (r"\b(?:marketing|retail\s+(?:customer|deposit|growth|status)|deposit\s+mix|product\s+mix)\b", 6),
        (r"\b(?:dorman\w*|new\s+customer\w*|onboard\w*|churn|retention|campaign|acquisition)\b", 5),
        (r"\b(?:account\s+status|retail|growth)\b", 3),
    ),
}

_BACKING_AFFINITY: dict[str, tuple[str, ...]] = {
    "rm": ("agency-banking", "credit", "ceo"),
    "customer-360": ("credit", "rm", "agency-banking"),
    "credit": ("ceo", "agency-banking", "cfo"),
    "agency-banking": ("ceo", "cfo", "credit"),
    "ceo": ("cfo", "credit", "agency-banking"),
    "cfo": ("ceo", "head-of-business", "agency-banking"),
    "head-of-business": ("cfo", "marketing", "credit"),
    "marketing": ("agency-banking", "head-of-business", "ceo"),
}


_SQUAD_COMPILED: dict[str, tuple[tuple[re.Pattern[str], int], ...]] = {
    desk: tuple(
        (re.compile(pat, 0 if "(?i:" in pat else re.I), weight)
        for pat, weight in pats
    )
    for desk, pats in _SQUAD_KEYWORDS.items()
}


def score_desks_deterministic(prompt: str, allowed_desks: list[str] | None = None) -> dict[str, int]:
    """Score all 8 banking specialist desks for a prompt (fast, deterministic, auditable)."""
    text = prompt or ""
    allowed = set(allowed_desks) if allowed_desks is not None else set(_SQUAD_COMPILED)
    scores: dict[str, int] = {}
    for desk, patterns in _SQUAD_COMPILED.items():
        if desk not in allowed or desk == "all-scope":
            continue
        pts = 0
        for compiled, weight in patterns:
            if compiled.search(text):
                pts += weight
        scores[desk] = pts
    return scores


def _first_desk_pos(prompt: str, desk: str) -> int:
    best = 10**9
    for compiled, _w in _SQUAD_COMPILED.get(desk, ()):
        m = compiled.search(prompt)
        if m and m.start() < best:
            best = m.start()
    return best


def plan_agent_squad(
    prompt: str,
    *,
    allowed_desks: list[str] | None = None,
    has_cif: bool = False,
    recent_questions: list[str] | None = None,
    use_llm: bool = True,
) -> dict[str, Any]:
    """Select complexity tier + 1-2 primary agents + 0-2 backing agents (max 4, RBAC-filtered)."""
    valid_desks = [d for d in (allowed_desks or list(_SQUAD_KEYWORDS)) if d in _SQUAD_KEYWORDS]
    if not valid_desks:
        return {"ok": False, "error": "no_authorized_desks"}

    scores = score_desks_deterministic(prompt, valid_desks)
    if has_cif and "customer-360" in scores:
        scores["customer-360"] += 5
    # Boost contextual continuity from recent questions slightly without overriding the current prompt
    if recent_questions:
        prev_scores = score_desks_deterministic(" ".join(recent_questions[-2:]), valid_desks)
        for desk, val in prev_scores.items():
            if val > 0 and scores.get(desk, 0) > 0:
                scores[desk] += 1

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], _first_desk_pos(prompt, kv[0]), kv[0]))
    positive = [(d, s) for d, s in ranked if s > 0]
    is_multi, sub_parts, dec_mode = _deterministic_decompose(prompt)
    words = len((prompt or "").split())

    # If no keyword matched clearly, fall back to safe default desk(s)
    if not positive:
        primary = ["ceo"] if "ceo" in valid_desks else [valid_desks[0]]
        backing = [d for d in _BACKING_AFFINITY.get(primary[0], ()) if d in valid_desks and d not in primary][:1]
        return {
            "ok": True,
            "complexity": "light",
            "mode": dec_mode,
            "method": "deterministic-default",
            "primary_agents": primary,
            "backing_agents": backing,
            "sub_questions": sub_parts,
            "scores": scores,
        }

    # Light / Medium / Heavy complexity determination
    strong = [d for d, s in positive if s >= 3]
    if len(strong) >= 3 or (is_multi and len(positive) >= 3) or (words >= 16 and len(positive) >= 3):
        complexity = "heavy"
        primary_count, backing_count = 2, 2
    elif len(strong) >= 2 or is_multi or len(positive) >= 2 and positive[1][1] >= 2:
        complexity = "medium"
        primary_count, backing_count = 2, 1
    else:
        complexity = "light"
        primary_count, backing_count = 1, 1

    primary = [d for d, _ in positive[:primary_count]]
    backing_candidates = [d for d, _ in positive[primary_count:]]
    for p in primary:
        for aff in _BACKING_AFFINITY.get(p, ()):
            if aff in valid_desks and aff not in primary and aff not in backing_candidates:
                backing_candidates.append(aff)
    backing = backing_candidates[:backing_count]

    # Ensure primary + backing stay strictly disjoint and capped at 4 total
    primary = list(dict.fromkeys(primary))[:2]
    backing = [b for b in dict.fromkeys(backing) if b not in primary][: max(0, 4 - len(primary))]

    # Optional LLM refinement ONLY for ambiguous medium/heavy requests when enabled
    method = "deterministic"
    if use_llm and settings.agent_llm_enabled and not positive[0][1] >= 8 and words >= 8:
        llm_raw = generate_with_qwen(
            (
                "You are the All-Scope Banking Squad Planner. Pick 1-2 primary agents and 0-2 backing agents "
                "from allowed_desks (max 4 total). Never choose a desk outside allowed_desks. "
                'Respond ONLY with JSON: {"complexity":"light|medium|heavy","primary":[str],"backing":[str]}. No markdown.'
            ),
            json.dumps({"question": (prompt or "")[:400], "allowed_desks": valid_desks, "suggested": {"primary": primary, "backing": backing}}),
            model=settings.llm_model,
            max_tokens=100,
            timeout=20.0,
            json_mode=True,
        )
        parsed = _extract_json(llm_raw)
        if parsed:
            p_llm = [d for d in (parsed.get("primary") or []) if d in valid_desks][:2]
            b_llm = [d for d in (parsed.get("backing") or []) if d in valid_desks and d not in p_llm][: max(0, 4 - len(p_llm))]
            if p_llm:
                primary = list(dict.fromkeys(p_llm))
                backing = list(dict.fromkeys(b_llm))
                if parsed.get("complexity") in {"light", "medium", "heavy"}:
                    complexity = parsed["complexity"]
                method = settings.llm_model

    return {
        "ok": True,
        "complexity": complexity,
        "mode": dec_mode,
        "method": method,
        "primary_agents": primary,
        "backing_agents": backing,
        "sub_questions": sub_parts,
        "scores": {k: v for k, v in ranked if v > 0},
    }


def _extract_json(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None


def _clean_sub_question(text: str) -> str:
    cleaned = re.sub(r"^\s*(?:\d+[.)]|[-•*])\s*", "", (text or "").strip())
    cleaned = re.sub(r"^\s*(?:also|and also|plus|then|next)[,:]?\s+", "", cleaned, flags=re.I)
    return re.sub(r"\s+", " ", cleaned).strip(" ;,")


def _deterministic_decompose(prompt: str) -> tuple[bool, list[str], str]:
    """Split clear multi-part prompts without breaking single concepts like 'accounts and balances'."""
    raw = (prompt or "").strip()
    if len(raw) < 6:
        return False, [raw] if raw else [], "single"

    # Pattern 1: "compare <A> and/with/vs <B>"
    m_cmp = re.fullmatch(
        r"(?i)\s*compare\s+([A-Za-z][A-Za-z0-9 .'-]{1,40}?)\s+(?:and|with|vs\.?|versus|to)\s+([A-Za-z][A-Za-z0-9 .'-]{1,40})[?.!]*\s*",
        raw,
    )
    if m_cmp:
        a, b = m_cmp.group(1).strip(), m_cmp.group(2).strip()
        a_low, b_low = a.lower(), b.lower()
        if not ({a_low, b_low} & _STOP_NAMES) or ("branch" in a_low and "branch" in b_low):
            if "branch" in a_low or "branch" in b_low:
                a_q = a if "branch" in a_low else f"find branch {a}"
                b_q = b if "branch" in b_low else f"find branch {b}"
            else:
                a_q = f"tell me about {a}"
                b_q = f"tell me about {b}"
            return True, [a_q, b_q], "compare"

    # Pattern 2: Multiple questions separated by '?'
    if raw.count("?") >= 2:
        parts = [_clean_sub_question(p) for p in raw.split("?")]
        parts = [p for p in parts if len(p) >= 3]
        if len(parts) >= 2:
            return True, parts[:4], "multi"

    # Pattern 3: Semicolon or numbered list
    if ";" in raw:
        parts = [_clean_sub_question(p) for p in raw.split(";")]
        parts = [p for p in parts if len(p) >= 3]
        if len(parts) >= 2:
            return True, parts[:4], "multi"
    if re.search(r"(?:^|\n|\s)\d+[.)]\s+\S+", raw):
        parts = [_clean_sub_question(p) for p in re.split(r"(?:^|\n|\s+)\d+[.)]\s+", raw)]
        parts = [p for p in parts if len(p) >= 3]
        if len(parts) >= 2:
            return True, parts[:4], "multi"

    # Pattern 4: Conjunction followed by a distinct action/question clause
    splitter = re.compile(
        r"(?i)(?:,?\s+\b(?:and\s+also|also|as\s+well\s+as|plus)\b\s+|,?\s+\band\b\s+(?=(?:how\s+many|what\s+(?:is|are)|who\s+is|which|where|tell\s+me|find|search|look\s*up|show|list|give\s+me|count|check|get|compare|total\s+number|details\s+(?:for|of|on))\b))"
    )
    parts = [_clean_sub_question(p) for p in splitter.split(raw)]
    parts = [p for p in parts if len(p) >= 3]
    if len(parts) >= 2:
        return True, parts[:4], "multi"

    # Pattern 5: "tell me about <Name1> and <Name2>" (two REAL capitalized proper names joined by 'and')
    m_pair = re.fullmatch(
        r"(?i:tell me about|who is|find|search|look up|details (?:for|of|on)|info (?:for|on|about))\s+(?:(?i:rm)\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?i:and)\s+(?:(?i:rm)\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)[?.!]*",
        raw,
    )
    if m_pair:
        verb, n1, n2 = m_pair.group(1), m_pair.group(2).strip(), m_pair.group(3).strip()
        if n1.lower() not in _STOP_NAMES and n2.lower() not in _STOP_NAMES:
            return True, [f"{verb} {n1}", f"{verb} {n2}"], "multi"

    return False, [raw], "single"


def decompose_question(
    prompt: str,
    dashboard_id: str,
    *,
    skill_context: dict[str, Any] | None = None,
    recent_questions: list[str] | None = None,
) -> dict[str, Any]:
    """Decompose a multi-part banking prompt into 1..4 standalone sub-questions."""
    raw = (prompt or "").strip()
    is_multi, parts, mode = _deterministic_decompose(raw)
    if is_multi:
        return {
            "ok": True,
            "is_multi_part": True,
            "mode": mode,
            "method": "deterministic",
            "sub_questions": parts[:4],
        }

    # Only invoke LLM decomposer when prompt is long enough and contains a potential compound separator
    word_count = len(raw.split())
    maybe_compound = word_count >= 7 and bool(re.search(r"\b(?:and|&|,|along with|both)\b", raw, re.I))
    if not maybe_compound or not settings.agent_llm_enabled:
        return {
            "ok": True,
            "is_multi_part": False,
            "mode": "single",
            "method": "deterministic",
            "sub_questions": [raw] if raw else [],
        }

    llm_raw = generate_with_qwen(
        (
            "You split compound banking questions into standalone sub-questions. "
            "If the prompt asks only ONE thing (e.g. 'show accounts and balances', 'fees and commission', "
            "'deposit and loan summary for one CIF'), return is_multi_part=false with the original prompt. "
            "If it genuinely asks 2 to 4 DISTINCT lookups, counts, entities, or comparisons, return "
            "is_multi_part=true and 2 to 4 standalone sub-questions (preserving entity names). "
            'Respond ONLY with JSON: {"is_multi_part": bool, "mode": "single|multi|compare", "sub_questions": [str]}. No markdown.'
        ),
        json.dumps(
            {
                "dashboard_id": dashboard_id,
                "skill": (skill_context or {}).get("skill", {}).get("id") if skill_context else dashboard_id,
                "recent_questions": (recent_questions or [])[-4:],
                "prompt": raw[:500],
            },
            default=str,
        ),
        model=settings.llm_model,
        max_tokens=180,
        timeout=30.0,
        json_mode=True,
    )
    parsed = _extract_json(llm_raw)
    if parsed and parsed.get("is_multi_part") and isinstance(parsed.get("sub_questions"), list):
        clean_parts = [_clean_sub_question(str(item)) for item in parsed["sub_questions"]]
        clean_parts = [p for p in clean_parts if len(p) >= 3][:4]
        if len(clean_parts) >= 2:
            parsed_mode = str(parsed.get("mode") or "multi")
            if parsed_mode not in {"multi", "compare"}:
                parsed_mode = "multi"
            return {
                "ok": True,
                "is_multi_part": True,
                "mode": parsed_mode,
                "method": settings.llm_model,
                "sub_questions": clean_parts,
            }
    return {
        "ok": True,
        "is_multi_part": False,
        "mode": "single",
        "method": settings.llm_model if parsed else "deterministic",
        "sub_questions": [raw] if raw else [],
    }


def _heuristic_brief(prompt: str, dashboard_id: str, as_of_date: str) -> dict[str, Any]:
    raw = (prompt or "").strip()
    low = raw.lower()

    # Explicit branch name search
    if m := re.search(r"(?i)\bbranch\s+(?:named|called)?\s*([A-Za-z][A-Za-z0-9 -]{2,35})$", raw):
        cand = m.group(1).strip(" ?.!,'\"")
        if cand.lower() not in _STOP_NAMES:
            return {
                "intent": "branch_lookup",
                "entity_type": "branch_name",
                "entity_value": cand,
                "target_tables": ["DTMAS_BRN_DETAILS_FCUBS"],
                "as_of_date": as_of_date,
                "goal": f"Find branch matching '{cand}' in live Oracle.",
            }

    # Explicit or bare person name (especially on RM tab)
    for pat in _RM_NAME_PATTERNS:
        if m := pat.search(raw):
            cand = re.sub(r"\s+", " ", m.group(1)).strip(" ?.!,'\"")
            words = [w.lower() for w in cand.split()]
            if words and all(w not in _STOP_NAMES for w in words) and len(cand) >= 3:
                return {
                    "intent": "rm_lookup",
                    "entity_type": "rm_name",
                    "entity_value": cand,
                    "target_tables": ["DTMAS_CIF_DETAILS_FCUBS", "TVMAS_CAS_DETAILS", "TVMAS_CL_DETAILS"],
                    "as_of_date": as_of_date,
                    "goal": f"Search live Oracle for Relationship Manager '{cand}' and retrieve portfolio metrics.",
                }

    # Bare 1-3 word proper name like "Andrew Zainga"
    if re.fullmatch(r"[A-Za-z][A-Za-z'-]{1,25}(?:\s+[A-Za-z][A-Za-z'-]{1,25}){0,2}", raw):
        words = [w.lower() for w in raw.split()]
        if words and all(w not in _STOP_NAMES for w in words) and (dashboard_id == "rm" or len(words) >= 2):
            return {
                "intent": "rm_lookup",
                "entity_type": "rm_name",
                "entity_value": raw,
                "target_tables": ["DTMAS_CIF_DETAILS_FCUBS", "TVMAS_CAS_DETAILS", "TVMAS_CL_DETAILS"],
                "as_of_date": as_of_date,
                "goal": f"Resolve '{raw}' as a Relationship Manager in live Oracle and fetch portfolio figures.",
            }

    # General data/count/ranking question against Oracle
    if re.search(r"\b(how many|count|total|list|which|who|top|bottom|average|avg|sum|highest|lowest|compare|tell me about)\b", low):
        tables = ["DTMAS_CIF_DETAILS_FCUBS", "DTMAS_BRN_DETAILS_FCUBS", "TVMAS_CAS_DETAILS", "TVMAS_CL_DETAILS"]
        if any(k in low for k in ("loan", "npl", "arrear", "emi", "overdue")):
            tables = ["TVMAS_CL_DETAILS", "TVMAS_ACCOUNT_PRODUCTS_LOANS", "DTMAS_BRN_DETAILS_FCUBS"]
        elif any(k in low for k in ("deposit", "saving", "casa", "dormant")):
            tables = ["TVMAS_CAS_DETAILS", "TVMAS_ACCOUNT_PRODUCTS", "DTMAS_BRN_DETAILS_FCUBS"]
        elif any(k in low for k in ("gl", "profit", "revenue", "income", "expense", "fee")):
            tables = ["TVMAS_GL_DET", "VW_GL_BAL", "FTMAS_ATN_REVENUE_DETAILS_FCUBS", "DTMAS_BRN_DETAILS_FCUBS"]
        return {
            "intent": "dynamic_oracle_query",
            "entity_type": "sql_question",
            "entity_value": "",
            "target_tables": tables,
            "as_of_date": as_of_date,
            "goal": "Inspect live Oracle schema, build a safe read-only SELECT, execute it, and verify the answer.",
        }

    return {
        "intent": "general",
        "entity_type": "none",
        "entity_value": "",
        "target_tables": [],
        "as_of_date": as_of_date,
        "goal": "Answer general banking question without unverified customer claims.",
    }


def build_retrieval_brief(
    prompt: str,
    dashboard_id: str,
    as_of_date: str,
    *,
    skill_context: dict[str, Any] | None = None,
    recent_questions: list[str] | None = None,
) -> dict[str, Any]:
    """Prompt-Builder Agent: converts raw question + skill context + history into a structured Retrieval Brief."""
    base = _heuristic_brief(prompt, dashboard_id, as_of_date)
    base["dashboard_id"] = dashboard_id
    base["skill_id"] = (skill_context or {}).get("skill", {}).get("id", dashboard_id) if skill_context else dashboard_id
    if base["intent"] in {"rm_lookup", "branch_lookup", "dynamic_oracle_query"}:
        return {"ok": True, "agent": "prompt-builder", "mode": "deterministic", "brief": base}
    if not settings.agent_llm_enabled:
        return {"ok": True, "agent": "prompt-builder", "mode": "deterministic", "brief": base}

    raw = generate_with_qwen(
        (
            "You are the Prompt-Builder Agent for a live banking Oracle AI system. "
            "Use the agent's skill context and recent questions so there is no context loss. "
            "Classify the question and extract any person/RM/branch name to look up in Oracle. "
            "Respond ONLY with JSON: "
            '{"intent":"rm_lookup|branch_lookup|dynamic_oracle_query|general",'
            '"entity_type":"rm_name|branch_name|sql_question|none",'
            '"entity_value":"string or empty",'
            '"goal":"one short sentence"}. No markdown.'
        ),
        json.dumps(
            {
                "dashboard_id": dashboard_id,
                "as_of_date": as_of_date,
                "skill": (skill_context or {}).get("skill"),
                "recent_questions": (recent_questions or [])[-5:],
                "question": (prompt or "")[:400],
            },
            default=str,
        ),
        model=settings.llm_model,
        max_tokens=160,
        timeout=35.0,
        json_mode=True,
    )
    parsed = _extract_json(raw)
    if parsed and parsed.get("intent") in {"rm_lookup", "branch_lookup", "dynamic_oracle_query", "general"}:
        new_intent = parsed["intent"]
        new_entity = str(parsed.get("entity_value") or base["entity_value"]).strip()[:80]
        if new_intent in {"rm_lookup", "branch_lookup"} and not new_entity:
            new_intent = "dynamic_oracle_query"
        merged = {
            **base,
            "intent": new_intent,
            "entity_type": str(parsed.get("entity_type") or base["entity_type"]),
            "entity_value": new_entity,
            "goal": str(parsed.get("goal") or base["goal"]).strip()[:200],
        }
        return {"ok": True, "agent": "prompt-builder", "mode": settings.llm_model, "brief": merged}
    return {"ok": True, "agent": "prompt-builder", "mode": "fallback-deterministic", "brief": base}


def draft_oracle_sql(
    question: str,
    schema_tables: dict[str, list[str]],
    as_of_date: str,
    *,
    skill_context: dict[str, Any] | None = None,
    previous_error: str = "",
) -> dict[str, Any]:
    """Query-Planner Agent: drafts one read-only Oracle SELECT strictly using verified schema columns."""
    if not settings.agent_llm_enabled:
        return {"ok": False, "error": "llm_disabled", "sql": ""}
    system = (
        "You are an Oracle SQL Query-Planner Agent. Write ONE safe read-only Oracle SELECT query "
        "using ONLY the EXACT table names and column names listed in available_schema. Rules: "
        "1) Never invent columns (do NOT add AS_OF_DATE, RECORD_STAT, STATUS, or EXEC_DATE unless that exact column name appears in available_schema for that table!). "
        "2) Never use SELECT *. 3) Never select PII (cust_name, email, phone, passport, dob, address). "
        "4) No semicolons, comments, DDL, or DML. 5) Only filter on EXEC_DATE = DATE 'YYYY-MM-DD' when EXEC_DATE is explicitly listed in that table's columns. "
        "6) Give every aggregate a clear alias (e.g. COUNT(*) AS total_count). "
        "7) For active loans in TVMAS_CL_DETAILS, use LON_STATUS = 'A'. "
        "8) In Flexcube DTMAS_BRN_DETAILS_FCUBS, open branches have RECORD_STAT = 'O' (never 'A'); prefer counting all rows unless asked for closed branches. "
        'Respond ONLY with JSON: {"sql":"SELECT ...","reason":"short explanation"}. No markdown.'
    )
    payload: dict[str, Any] = {
        "question": safe_question(question) or question[:300],
        "default_as_of_date": as_of_date,
        "skill": ((skill_context or {}).get("skill") or {}).get("id"),
        "available_schema": schema_tables,
    }
    if previous_error:
        payload["fix_previous_error"] = previous_error[:300]
    user = json.dumps(payload, separators=(",", ":"))
    raw = generate_with_qwen(
        system,
        user,
        model=settings.llm_model,
        max_tokens=260,
        timeout=45.0,
        json_mode=True,
    )
    parsed = _extract_json(raw)
    sql = str((parsed or {}).get("sql") or "").strip()
    if not sql:
        return {"ok": False, "error": "no_sql_generated", "sql": ""}
    return {
        "ok": True,
        "agent": "query-planner",
        "model": settings.llm_model,
        "sql": sql,
        "reason": str(parsed.get("reason") or "")[:200],
    }
