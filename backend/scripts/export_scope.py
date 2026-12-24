"""Build a training-only schema map using the reviewed query registry. No DB access."""

import json
from pathlib import Path

from sqlglot import exp, parse_one

from app.db.import_reporting import approved_columns
from app.services.banking_metrics import metric_catalog
from app.services.query_registry import APPROVED_QUERY_REGISTRY, catalog_statements
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

PATH = Path(__file__).resolve().parents[1] / "training" / "scope-catalog.json"


def compile_catalog():
    columns = approved_columns()
    queries = {}
    for name, sql, _ in catalog_statements():
        tree = parse_one(sql, read="oracle")
        ctes = {cte.alias.upper() for cte in tree.find_all(exp.CTE)}
        tables = {t.name.upper() for t in tree.find_all(exp.Table)} - ctes
        used = {c.name.upper() for c in tree.find_all(exp.Column)}
        query = APPROVED_QUERY_REGISTRY[name]
        queries[name] = {
            "sources": {t: sorted(used & columns[t].keys()) for t in sorted(tables)},
            "scope": query.scope,
            "description": query.description,
            "requires": list(query.required_params),
        }
    metrics = {}
    for wid, item in metric_catalog().items():
        tools = item["tool"].split(" + ")
        if wid == "c360-profile":
            tools.append("CUSTOMER_PROFILE_FCUBS")
        assert set(tools) <= queries.keys(), (wid, tools)
        metrics[wid] = {
            "title": item["title"],
            "scope": item["scope"],
            "queries": tools,
            "desks": sorted(d for d, ids in DASHBOARD_ALL_WIDGETS.items() if wid in ids),
        }
    assert (
        len(columns) == 24
        and {t for spec in queries.values() for t in spec["sources"]} == columns.keys()
    )
    return {"objects": sorted(columns), "queries": queries, "reports": metrics}


if __name__ == "__main__":
    data = compile_catalog()
    PATH.write_text(
        json.dumps(data, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    print({key: len(group) for key, group in data.items()})
