"""Independent, deterministic review of every report batch before it can be used.

Only report metadata enters the review graph. The reviewers have no database,
model or network tools. Rejection suppresses the entire batch, including chart
actions and narration. A comparison passes through here once for each period.
"""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.schemas.assistant import LangGraphStep
from app.services.banking_metrics import metric_catalog
from app.services.context_resolver import ContextError


class Review(TypedDict, total=False):
    requested: list[str]
    day: str
    demo: bool
    customer: bool
    account: bool
    manager: bool
    metadata: dict[str, dict]
    scope_check: LangGraphStep
    evidence_check: LangGraphStep


def _stop():
    raise ContextError(
        "Report verification failed. No results were released. Check the selected scope, "
        "reporting date and source, then retry.",
        409,
    )


def _scope(state: Review):
    catalog = metric_catalog()
    scopes = set()
    if not set(state["metadata"]) <= set(state["requested"]) <= set(catalog):
        _stop()
    for report, item in state["metadata"].items():
        expected = catalog[report]["scope"]
        actual = item["scope"] or expected
        if actual == "account":
            if expected != "customer" or not state["account"]:
                _stop()
        elif expected != actual:
            _stop()
        if expected == "customer" and not state["customer"]:
            _stop()
        if item["count"] and expected == "relationship-manager" and not state["manager"]:
            _stop()
        if (
            item["count"]
            and expected == "customer"
            and actual == "customer"
            and state["account"]
            and not item["scope_note"]
        ):
            _stop()
        scopes.add(actual.replace("-", " "))
    detail = ", ".join(sorted(scopes)) or "no returned reports"
    return {
        "scope_check": LangGraphStep(
            node="scope_review",
            status="ok",
            detail=f"Checked report IDs and scope against the approved request ({detail}).",
        )
    }


def _evidence(state: Review):
    origins = set()
    gaps = len(set(state["requested"]) - set(state["metadata"]))
    for item in state["metadata"].values():
        source = item["source"]
        if item["as_of_date"] != state["day"] or bool(item["demo"]) != state["demo"]:
            _stop()
        if source in {"unsupported", "unavailable"}:
            if item["count"]:
                _stop()
            gaps += 1
            continue
        if source != "partial":
            allowed = {"demo-reporting"} if state["demo"] else {"oracle-thin", "postgres-snapshot"}
            if source not in allowed:
                _stop()
        if source in {"demo-reporting", "postgres-snapshot"} and not item["snapshot_id"]:
            _stop()
        origins.add((source if source != "partial" else None, item["snapshot_id"]))
        if source == "partial" or item["possibly_truncated"] or not item["count"]:
            gaps += 1
    if (
        len({origin for origin, _ in origins if origin}) > 1
        or len({snapshot for _, snapshot in origins}) > 1
    ):
        _stop()
    detail = f"Checked source and date for {len(state['metadata'])} reports on {state['day']}."
    if gaps:
        detail += f" Empty, partial or unavailable reports: {gaps}."
    return {
        "evidence_check": LangGraphStep(
            node="evidence_review",
            status="fallback" if gaps else "ok",
            detail=detail,
        )
    }


def _compile():
    graph = StateGraph(Review)
    graph.add_node("scope_reviewer", _scope)
    graph.add_node("evidence_reviewer", _evidence)
    for name in ("scope_reviewer", "evidence_reviewer"):
        graph.add_edge(START, name)
        graph.add_edge(name, END)
    return graph.compile()


_REVIEWERS = _compile()


def review_reports(requested, reports, day, *, demo, customer, account, manager):
    if not requested and not reports:
        return []
    keys = (
        "scope",
        "scope_note",
        "demo",
        "as_of_date",
        "snapshot_id",
        "source",
        "possibly_truncated",
    )
    metadata = {
        name: {**{key: report.get(key) for key in keys}, "count": len(report["rows"])}
        for name, report in reports.items()
    }
    result = _REVIEWERS.invoke(
        {
            "requested": requested,
            "metadata": metadata,
            "day": str(day),
            "demo": demo,
            "customer": bool(customer),
            "account": bool(account),
            "manager": bool(manager),
        }
    )
    return [result["scope_check"], result["evidence_check"]]
