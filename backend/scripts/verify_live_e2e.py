"""Verify the live auth, Oracle reports, and custom views over HTTP."""
from __future__ import annotations

import argparse
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html import unescape
from pathlib import Path
from threading import local
from time import monotonic
from urllib.parse import urljoin, urlsplit

import httpx

DATE = "2025-12-31"
TABS = (
    ("customer-360", "accounts and balances", "c360-accounts"),
    ("ceo", "non-performing loans by segment", "ceo-npl-segment"),
    ("cfo", "branch profitability", "cfo-branch-profit"),
    ("rm", "portfolio deposit trend", "rm-deposit-trend"),
    ("head-of-business", "HNI deposit balances", "hob-deposit-trend"),
    ("marketing", "retail deposit growth", "mkt-deposit-growth"),
    ("credit", "past due by branch", "crd-arrears-branch"),
    ("agency-banking", "deposit inflows", "agb-top-inflow"),
)
STAGES = (
    "all tabs", "multi-metric", "reporting date", "follow-up", "gradient styles",
    "custom ranking", "combined filters", "valid empty custom views", "false positives", "decision support",
    "alternate ranking measures", "three simultaneous filters", "numeric empty views",
    "unsupported custom requests", "styled custom views",
)
CUSTOMER_RESOURCES = (
    "profile", "accounts", "loans", "kpis", "summary", "deposit-history", "inflow-outflow",
    "delinquency", "cross-border", "transaction-channels", "credit-utilisation",
)
PREFIXES = ("Show", "Bring up", "Pull up", "Display", "Give me", "Open", "Please show", "Let me see")
CONTEXTS = ("morning review", "hand-off", "branch briefing", "close checklist", "management pack", "portfolio review")


def sign_in(base, keycloak):
    with httpx.Client(base_url=base, follow_redirects=True, timeout=30, trust_env=False) as client:
        page = client.get("/api/auth/login")
        form = re.search(r'<form\b[^>]*\bid="kc-form-login"[^>]*\baction="([^"]+)"', page.text)
        if not form:
            raise RuntimeError(f"Keycloak sign-in form unavailable (HTTP {page.status_code}).")
        target = urljoin(str(page.url), unescape(form[1]))
        target_origin = urlsplit(target)
        allowed_origin = urlsplit(keycloak)
        if (target_origin.scheme, target_origin.netloc) != (allowed_origin.scheme, allowed_origin.netloc):
            raise RuntimeError("Keycloak form origin differs from the configured sign-in origin.")
        if target_origin.hostname in {"localhost", "127.0.0.1"} and target_origin.scheme == "http":
            # Browsers accept Keycloak's secure login cookies on localhost. HTTPX uses CookieJar.
            for cookie in client.cookies.jar:
                if cookie.name in {"AUTH_SESSION_ID", "KC_RESTART"}:
                    cookie.secure = False
        logged_in = client.post(target, data={
            "username": os.environ["BANKING_SMOKE_USER"],
            "password": os.environ["BANKING_SMOKE_PASSWORD"],
        })
        if logged_in.is_error:
            raise RuntimeError(f"Keycloak sign-in returned HTTP {logged_in.status_code}.")
        identity = client.get("/api/auth/me").json()
        if not identity.get("authenticated"):
            raise RuntimeError("No authenticated Keycloak session was established.")
        return client.cookies.get("session")


def request_case(stage, index, branch_name, currency="MWK"):
    dashboard, phrase, wid = TABS[index % len(TABS)]
    prefix = PREFIXES[(index // len(TABS)) % len(PREFIXES)]
    context = CONTEXTS[(index // 64) % len(CONTEXTS)]
    base = f"{prefix} {phrase} for our {context} (case {index + 1})"
    extra = {}
    if stage == 1:
        second = "loan position" if wid == "c360-accounts" else "accounts and balances"
        base += f" and {second}"
    if stage == 2:
        base += f" as of {DATE}"
    if stage == 3:
        base = f"Show those as of {DATE} for the {context} (case {index + 1})"
        extra["previous_metric_ids"] = [wid]
    if stage == 4:
        colors = ("navy, lime, cyan, and #a04fc9", "teal to amber via rose and #128acd")
        base += f" with a gradient from {colors[(index // 7) % len(colors)]}"
    if 5 <= stage <= 9:
        dashboard, wid = "agency-banking", "agb-top-inflow"
        ranked = 1 + index % 8
        base = f'{prefix} top {ranked} deposit inflows, custom view for {context} (case {index + 1})'
        if stage == 6:
            base += f' where branch is "{branch_name}" and branch = "{branch_name}"'
        if stage == 7:
            base += ' where branch = "Branch outside this snapshot"'
        if stage == 8:
            unsupported = ("where device = KIOSK", "by agent", "by currency", "where currency > 2",
                           f'where branch is "{branch_name}" or branch = "Other"')
            base += " " + unsupported[index % len(unsupported)]
        if stage == 9:
            base = f"{prefix} deposit inflows for {context} (case {index + 1}) and tell me what should I investigate next"
    if stage >= 10:
        dashboard, wid = "agency-banking", "agb-top-inflow"
        ranked = 1 + index % 8
        base = f"{prefix} top {ranked} deposit inflows in a custom view for the {context} (case {index + 1})"
        if stage == 10:
            base += "; rank by transactions"
        elif stage == 11:
            wid = "agb-inflow-by-account-currency"
            base = f'{prefix} deposit inflows by account currency for {context} (case {index + 1})'
            base += f' where branch is "{branch_name}" and currency = {currency} and deposit inflow above MWK {1+index%100}'
        elif stage == 12:
            base += " where deposit inflow above MWK 999999999999999999"
        elif stage == 13:
            rejected = ("by agent", "where device = ATM", "where deposit inflow above unavailable",
                        f'where branch is "{branch_name}" or branch = "Other"', "where account holder contains Example")
            base += " " + rejected[index % len(rejected)]
        elif stage == 14:
            stops = ("navy, teal, salmon and hsl(280, 80%, 40%)", "gold to plum via #abc and rgb(15, 93, 42)")
            base += " as a horizontal bar chart with a gradient from " + stops[index % 2]
    return {"prompt": base, "dashboard_id": dashboard, **extra}, wid


def verdict(stage, response, required):
    if response.status_code != 200:
        return f"HTTP {response.status_code}"
    data = response.json()
    reports = data.get("datasets", {})
    views = data.get("custom_widgets", [])
    if stage in (8, 13):
        return "unexpected report or view" if reports or views else None
    if required not in data.get("widget_ids", []) or not reports:
        return "wrong or missing metric"
    if any(report.get("source") not in {"oracle-thin", "partial"} for report in reports.values()):
        return "Oracle result unavailable"
    summary = data.get("summary", "")
    if "Descriptive analysis." not in summary or "Prescriptive next steps." not in summary:
        return "report missing descriptive or prescriptive analysis"
    if stage == 1 and len(reports) != 2:
        return "combined metric missing or overmatched"
    if stage == 2 and data.get("as_of_date") != DATE:
        return "wrong as-of date"
    if stage == 4 and not any(action.get("type") == "set_gradient" and len(action["palette"]) == 4
                             for action in data.get("ui_actions", [])):
        return "gradient does not have four stops"
    if stage in (5, 6, 7):
        if len(views) != 1 or views[0].get("id") not in reports:
            return "expected custom widget missing"
        if stage in (5, 6) and not views[0]["rows"]:
            return "expected matching Oracle rows"
        if stage == 7 and (views[0]["rows"] or not views[0].get("message")):
            return "empty custom view mislabeled"
    if stage == 9 and "prior period" not in data.get("summary", ""):
        return "missing grounded follow-up"
    if stage in (10, 11, 12, 14):
        if len(views) != 1 or views[0].get("id") not in reports:
            return "expected custom widget missing"
        rows = views[0]["rows"]
        if stage == 12 and (rows or not views[0].get("message")):
            return "threshold empty view mislabeled"
        if stage != 12 and not rows:
            return "expected matching Oracle rows"
        if stage == 10 and (views[0].get("primary_measure") != "transactions"
                            or [row["transactions"] for row in rows] != sorted((row["transactions"] for row in rows), reverse=True)):
            return "ranking used the wrong measure"
        if stage == 14 and not any(action.get("type") == "set_gradient" and len(action["palette"]) == 4
                                  for action in data.get("ui_actions", [])):
            return "custom chart gradient does not have four stops"
    return None


def check_availability(base, keycloak, common, passes, report_path):
    results = []
    session_cookie = sign_in(base, keycloak)
    refreshed = monotonic()
    with httpx.Client(base_url=base, timeout=30, trust_env=False) as client:
        for cycle in range(passes):
            if monotonic() - refreshed > 150:
                session_cookie = sign_in(base, keycloak)
                refreshed = monotonic()
            headers = {"Cookie": f"session={session_cookie}"}
            started = monotonic()
            failures = []
            try:
                services = client.get("/api/health").json()["services"]
                for service in ("oracle", "postgres", "redis"):
                    if not services[service].startswith("connected"):
                        failures.append(f"{service} unavailable")
                if services.get("auth") != "keycloak-enabled":
                    failures.append("SSO unavailable")
                model = client.get("/api/health/model").json()
                for service in ("llm", "embedding"):
                    if not model.get(service, "").startswith(("available", "connected", "online", "ready", "reachable")):
                        failures.append(f"{service} unavailable")
                denied = client.post("/api/assistant/query", json=common, headers={"Cookie": ""})
                if denied.status_code != 401:
                    failures.append("unauthenticated query returned a status other than 401")
                if client.get("/api/query-registry", headers=headers).status_code != 403:
                    failures.append("registry metadata visible to regular test identity")
                resolved = client.post("/api/search/resolve", headers=headers, json={
                    "identifier": common["cif"], "as_of_date": DATE,
                })
                if resolved.status_code != 200 or not resolved.json().get("verified"):
                    failures.append("Oracle customer resolution unavailable")
                for resource in CUSTOMER_RESOURCES:
                    reply = client.get(f"/api/customers/{common['cif']}/{resource}", headers=headers,
                                       params={"as_of_date": DATE})
                    if reply.status_code != 200 or reply.json().get("source") not in {"oracle-thin", "partial"}:
                        failures.append(f"{resource} unavailable")
                for dashboard, _, _ in TABS:
                    metrics = client.get(f"/api/dashboards/{dashboard}/metrics", headers=headers)
                    query = client.post("/api/assistant/query", headers=headers, json={
                        **common, "prompt": "show everything", "dashboard_id": dashboard,
                    })
                    if metrics.status_code != 200 or query.status_code != 200:
                        failures.append(f"{dashboard} unavailable")
                        continue
                    listed = {metric["id"] for metric in metrics.json()["metrics"]}
                    datasets = query.json()["datasets"]
                    if listed != set(datasets) or any(data.get("source") not in {"oracle-thin", "partial"}
                                                       for data in datasets.values()):
                        failures.append(f"{dashboard} report coverage incomplete")
                for stage in (10, 12, 13, 14):
                    payload, wid = request_case(stage, cycle, "Unknown")
                    response = client.post("/api/assistant/query", headers=headers, json={**common, **payload})
                    problem = verdict(stage, response, wid)
                    if problem:
                        failures.append(f"{STAGES[stage]}: {problem}")
                for dashboard, prompt, expected, required_text in (
                    ("customer-360", "What could we offer this customer based on his balances and risk score?",
                     {"c360-month-end", "c360-profile", "c360-delinquency"}, "banker"),
                    ("marketing", "How can AI help us grow the bank?",
                     {"mkt-customer-growth", "mkt-deposit-growth", "mkt-retail-status"}, "pilot"),
                    ("agency-banking", "top 3 depsoit inflws blu gren yelow graident",
                     {"agb-top-inflow"}, "gradient"),
                ):
                    response = client.post("/api/assistant/query", headers=headers, json={
                        **common, "prompt": prompt, "dashboard_id": dashboard,
                    })
                    posted = response.json() if response.status_code == 200 else {}
                    summary = posted.get("summary", "").lower()
                    if (not expected <= set(posted.get("widget_ids", [])) or required_text not in summary
                            or "descriptive analysis." not in summary or "prescriptive next steps." not in summary):
                        failures.append(f"{dashboard} decision or natural-language verification failed")
            except (httpx.HTTPError, ValueError, KeyError) as error:
                failures.append(type(error).__name__)
            results.append({"cycle": cycle + 1, "failures": failures, "seconds": round(monotonic() - started, 2)})
            passed = sum(not row["failures"] for row in results)
            print(f"System pass {cycle + 1}/{passes}: {len(failures)} issue(s)", flush=True)
            report_path.write_text(json.dumps({"passed": passed, "cycles": results}, indent=2), encoding="utf-8")
    return int(any(row["failures"] for row in results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://localhost:5173")
    parser.add_argument("--keycloak", default="http://localhost:8082")
    parser.add_argument("--per-stage", type=int, default=10_000)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--custom-only", action="store_true", help="Run the five additional custom-view stages")
    parser.add_argument("--stage", type=int, choices=range(1, len(STAGES) + 1),
                        help="Replay just one previous live validation stage")
    parser.add_argument("--health-passes", type=int, default=0,
                        help="Run this many complete service, access, and dashboard checks")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    cif = os.environ["BANKING_SMOKE_CIF"]
    if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", cif):
        raise ValueError("The live smoke fixture identifier is invalid.")
    if urlsplit(args.base).hostname not in {"localhost", "127.0.0.1"}:
        raise ValueError("Run the live load suite against the local workbench.")
    assert date.fromisoformat(DATE).isoformat() == DATE
    common = {"cif": cif, "as_of_date": DATE, "narrate": False}
    if args.health_passes > 0:
        return check_availability(args.base, args.keycloak, common, args.health_passes, args.report)
    workers = local()
    session_cookie = sign_in(args.base, args.keycloak)
    refreshed = monotonic()
    with httpx.Client(base_url=args.base, timeout=45, trust_env=False) as client:
        health = client.get("/api/health").json()["services"]
        if not health["oracle"].startswith("connected") or health["redis"] != "connected":
            raise RuntimeError("This suite requires live Oracle and Redis.")
        client.cookies.set("session", session_cookie)
        placement_total = placements_with_rows = 0
        for dashboard, _, _ in TABS:
            result = client.post("/api/assistant/query", json={**common, "dashboard_id": dashboard, "prompt": "show everything"})
            result.raise_for_status()
            datasets = result.json()["datasets"]
            if not datasets or any(data["source"] not in {"oracle-thin", "partial"} for data in datasets.values()):
                raise RuntimeError(f"One or more approved metrics are unavailable on {dashboard}: " +
                                   ", ".join(wid for wid, data in datasets.items() if data["source"] not in {"oracle-thin", "partial"}))
            placement_total += len(datasets)
            placements_with_rows += sum(bool(data["rows"]) for data in datasets.values())
            print(f"{dashboard}: {len(datasets)} live reports, {sum(bool(data['rows']) for data in datasets.values())} with rows", flush=True)
        agency = client.post("/api/assistant/query", json={**common, "dashboard_id": "agency-banking",
                             "prompt": "Show top 10 deposit inflows"})
        agency.raise_for_status()
        rows = agency.json()["datasets"]["agb-top-inflow"]["rows"]
        assert len(rows) == 10
        branch_name = next(str(row["branch_name"]) for row in rows if row.get("branch_name") and '"' not in str(row["branch_name"]))
        currency = "MWK"
        if args.custom_only or args.stage == 12:
            currency_view = client.post("/api/assistant/query", json={
                **common, "dashboard_id": "agency-banking", "prompt": "Show deposit inflows by account currency",
            })
            currency_view.raise_for_status()
            currency_rows = currency_view.json()["datasets"]["agb-inflow-by-account-currency"]["rows"]
            sample = next(row for row in currency_rows if row.get("branch_name") and '"' not in row["branch_name"]
                          and row.get("currency") and row.get("credit_inflow_lcy", 0) > 100)
            branch_name, currency = sample["branch_name"], sample["currency"]
    report = {"oracle_placements": placement_total, "placements_with_rows": placements_with_rows, "stages": {}}

    def run(case):
        stage, i = case
        if not hasattr(workers, "client"):
            workers.client = httpx.Client(base_url=args.base, timeout=45, trust_env=False)
        payload, wid = request_case(stage, i, branch_name, currency)
        try:
            response = workers.client.post("/api/assistant/query", json={**common, **payload},
                                           headers={"Cookie": f"session={session_cookie}"})
        except httpx.HTTPError as error:
            return type(error).__name__
        return verdict(stage, response, wid)

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        indices = [args.stage - 1] if args.stage else range(10, len(STAGES)) if args.custom_only else range(10)
        for stage in indices:
            name = STAGES[stage]
            outcome = {"passed": 0, "failed": 0, "failures": {}}
            report["stages"][name] = outcome
            for start in range(0, args.per_stage, 100):
                if monotonic() - refreshed > 150:
                    session_cookie = sign_in(args.base, args.keycloak)
                    refreshed = monotonic()
                cases = [(stage, i) for i in range(start, min(start + 100, args.per_stage))]
                for reason in executor.map(run, cases):
                    if reason:
                        outcome["failed"] += 1
                        outcome["failures"][reason] = outcome["failures"].get(reason, 0) + 1
                    else:
                        outcome["passed"] += 1
                completed = outcome["passed"] + outcome["failed"]
                if completed % 500 == 0 or completed == args.per_stage:
                    print(f"{stage + 1:02} {name}: {outcome['passed']:,}/{completed:,} passed", flush=True)
                    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
                if outcome["failures"].get("HTTP 401", 0) > 8:
                    raise RuntimeError("The HTTP session expired during the live check.")
    return int(any(stage["failed"] for stage in report["stages"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
