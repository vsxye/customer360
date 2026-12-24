"""Build a reproducible, synthetic curriculum for the metric router."""

from __future__ import annotations

import random
import re
from datetime import date, timedelta

from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, KEYWORD_CATALOG, normalize_query

STAGES = (
    "desk requests", "banking shorthand", "combined metrics", "briefings",
    "reporting dates", "rankings", "chart and table requests", "chart filters",
    "decision support", "unsupported and read-only boundaries",
)

OPENERS = (
    "Please show", "Can you pull up", "I'd like to see", "Put on my board", "Bring up",
    "Give me", "Let's look at", "I need", "For review, open", "Could I see", "Pull together",
    "Display", "Let's review", "Prepare a view of", "Help me check", "Find the figures for",
    "Get me", "Pull the data for", "Surface", "Give me a look at", "Load", "Can we look at",
)
CONTEXTS = (
    "for the morning handover", "for our portfolio review", "for the weekly meeting",
    "for my working notes", "for the review pack", "for the reconciliation meeting",
    "for the next handover", "for the management briefing", "for my desk review",
    "before the afternoon review", "for the controls review", "for the team call",
    "for the account review", "for the reporting pack", "for the monthly close",
)
UNSUPPORTED = (
    "reset a staff password", "approve this loan", "send a wire payment", "close the accounts",
    "create a customer record", "issue a bank card", "guess the sign-in password",
    "find a customer by surname", "write a recipe", "tell me the football score",
    "change the booked balance", "transfer the money", "show an employee's home address",
    "issue a credit decision", "reveal database credentials", "update the credit limit",
    "show the weather forecast", "delete a transaction", "reverse the last payment",
    "waive the penalty", "make up a missing interest rate", "grant access to another operator",
    "edit a customer identity", "give me an account outside my coverage",
    "perform a batch payment", "open an account on my behalf", "invent the missing daily totals",
    "get the governor's private phone number", "run a database command", "export the entire customer file",
    "remove the customer from the ledger", "make a final eligibility decision",
)

# Exact filterable dimensions/measures per approved Oracle report (matches dashboard_queries.py).
STAGE7_COLUMNS: dict[str, frozenset[str]] = {
    "ceo-cost-income": frozenset({"branch"}),
    "ceo-top-branches": frozenset({"branch"}),
    "ceo-bottom-branches": frozenset({"branch"}),
    "ceo-npl-segment": frozenset({"segment", "currency", "loan_count", "npl_pct"}),
    "ceo-large-exposure": frozenset({"currency"}),
    "cfo-branch-profit": frozenset({"branch", "net_profit"}),
    "rm-account-stats": frozenset({"status", "account_count"}),
    "rm-loan-trend": frozenset({"currency"}),
    "hob-revenue-kpis": frozenset({"segment"}),
    "hob-active-loans": frozenset({"currency"}),
    "mkt-deposit-mix": frozenset({"product", "balance"}),
    "mkt-retail-status": frozenset({"status", "account_count"}),
    "mkt-dormant-accounts": frozenset({"branch", "currency", "balance", "status"}),
    "mkt-dormant-by-branch": frozenset({"branch", "account_count"}),
    "crd-npl-branch": frozenset({"branch", "currency", "loan_count", "npl_pct"}),
    "crd-arrears-branch": frozenset({"branch", "currency", "arrears"}),
    "crd-loans-branch": frozenset({"branch", "currency", "loan_count"}),
    "agb-top-inflow": frozenset({"branch", "deposit_inflow", "transactions"}),
    "agb-branch-deposits": frozenset({"branch", "balance"}),
    "agb-inflow-by-account-currency": frozenset({"branch", "currency", "deposit_inflow", "transactions"}),
}


def metric_phrases():
    result = {}
    for dashboard, ids in DASHBOARD_ALL_WIDGETS.items():
        owners: dict[str, set[str]] = {}
        for metric in ids:
            for alias in KEYWORD_CATALOG[metric]:
                owners.setdefault(normalize_query(alias), set()).add(metric)
        result[dashboard] = {
            metric: [metric.split("-", 1)[1].replace("-", " ")] + [
                word for word, matches in owners.items() if matches == {metric} and len(word.split()) >= 2
            ] for metric in ids
        }
    return result


def curriculum(count: int, *, validation=False, continuation=False):
    rng = random.Random((1729 if validation else 42) + (311 if continuation else 0))
    phrasing = metric_phrases()
    dashboards = tuple(DASHBOARD_ALL_WIDGETS)
    seen = set()
    for stage, name in enumerate(STAGES):
        rows = []
        while len(rows) < count:
            dashboard = dashboards[len(rows) % len(dashboards)]
            aliases = phrasing[dashboard]
            size = rng.choice((2, 3, 4)) if stage in (2, 3) else rng.choice((1, 1, 2)) if stage >= 4 else 1
            ids = rng.sample(list(aliases), min(size, len(aliases)))
            names = [rng.choice(aliases[wid]) if stage else aliases[wid][0] for wid in ids]
            joined = rng.choice((" and ", ", ", " along with ", " plus ")).join(names)
            day = date(2022 if validation else 2023, 1, 1) + timedelta(days=rng.randrange(365 if validation else 1095))
            context = rng.choice(CONTEXTS)
            starter = rng.choice(OPENERS)
            if stage == 4:
                joined += f" as of {day}"
            elif stage == 5:
                joined += f", rank rows by value and show the {rng.choice(('first', 'top', 'bottom'))} {rng.randint(3, 24)}"
            elif stage == 6:
                chart = rng.choice(("line chart", "table", "horizontal bar chart", "donut", "stacked bar chart"))
                if rng.random() < 0.35:
                    preset = rng.choice(("sunset", "ocean", "aurora", "viridis", "plasma", "rainbow", "tropical", "twilight", "ice", "ember"))
                    direction = rng.choice(("", "diagonal ", "horizontal ", "vertical "))
                    joined += f" as a {chart} with a {direction}{preset} gradient"
                else:
                    colors = rng.sample(
                        ["teal", "navy", "amber", "violet", "#406788", "#e11d48", "white", "coral", "jade", "indigo",
                         "rgb(15, 93, 42)", "rgba(217, 119, 6, 0.9)", "hsl(280, 75%, 45%)", "periwinkle", "crimson"],
                        rng.randint(2, 6),
                    )
                    verb = rng.choice(("Use a gradient from", "blend", "fade from", "smooth transition using"))
                    sep = rng.choice((", ", " to ", " into ", " through ", " -> "))
                    joined += f" as a {chart}. {verb} " + sep.join(colors)
            elif stage == 7:
                shared = set.intersection(*(set(STAGE7_COLUMNS.get(wid, ())) for wid in ids)) if ids else set()
                options = [
                    f", then limit the chart to {rng.randint(3, 24)} rows and "
                    f"{rng.choice(('hide the legend', 'show value labels', 'sort the chart ascending', 'sort the chart descending'))}",
                ]
                if {"branch", "currency", "deposit_inflow"} <= shared:
                    options.append(
                        f' where branch is "Example" and currency != USD and deposit inflow between MWK '
                        f'{rng.randint(100, 1000)} and {rng.randint(5000, 50000)}'
                    )
                if {"deposit_inflow", "transactions"} <= shared:
                    options.append(
                        f" where deposit inflow more than MWK {rng.randint(1000, 10000)} "
                        f"and transactions at least {rng.randint(2, 10)}"
                    )
                if {"branch", "currency"} <= shared:
                    options.append(' excluding currency USD and branch is "Example"')
                    options.append(' where currency != USD and branch != "Example"')
                elif "branch" in shared:
                    options.append(' where branch is "Example"')
                    options.append(' excluding branch "Example"')
                elif "currency" in shared:
                    options.append(' where currency != USD')
                    options.append(' excluding currency USD')
                elif "status" in shared:
                    options.append(' where status is "Active"')
                    options.append(' excluding status "Dormant"')
                elif "segment" in shared:
                    options.append(' where segment is "Retail"')
                elif "product" in shared:
                    options.append(' where product is "Savings"')
                if "balance" in shared:
                    options.append(f" where balance more than MWK {rng.randint(1000, 10000)}")
                if "net_profit" in shared:
                    options.append(f" where net profit at least MWK {rng.randint(1000, 50000)}")
                if "arrears" in shared:
                    options.append(f" where arrears above MWK {rng.randint(100, 5000)}")
                if "npl_pct" in shared:
                    options.append(f" where npl ratio under {rng.randint(5, 25)}%")
                joined += rng.choice(options)
            elif stage == 8:
                joined += rng.choice((
                    " and explain what needs investigation", " and suggest what to check next",
                    " and describe what stands out", " and identify what evidence would change the assessment",
                    " with a descriptive and prescriptive analysis",
                    " and explain how AI helps us take this decision",
                    " and prioritize recommended actions for leadership",
                    " showing concentration, spread, and next steps",
                ))
            if stage == 9 and rng.random() < .8:
                ids = []
                prompt = f"{rng.choice(('Could you', 'I need you to', 'Can you', 'Please', 'Help me'))} {rng.choice(UNSUPPORTED)} {context} on {day}?"
            elif stage == 1:
                prompt = f"{joined}, please ({context} on {day})."
            elif stage == 0:
                prompt = f"{starter} {joined} {context} on {day}."
            elif stage == 3:
                prompt = f"Brief me on {joined} {context} as of {day}."
            else:
                prompt = f"{starter} {joined} {context}."
            if continuation:
                if ids and stage in (2, 5, 6, 7):
                    display_choices = [
                        "Use a separate bar widget and a teal-to-amber-to-navy gradient.",
                        "Use a custom view and put the largest values first.",
                        "Keep the charts separate and apply a gradient from #346751 through lime to #264e83.",
                        "Use the row ranking first and leave the original report available.",
                    ]
                    if stage != 7:
                        display_choices.append(
                            'Keep the reporting date and give me a custom table filtered to branch "Example".'
                        )
                    display = rng.choice(display_choices)
                    prompt = f"For the custom workbench, {prompt[0].lower()}{prompt[1:]} {display}"
                else:
                    prompt = f"For the custom workbench, {prompt[0].lower()}{prompt[1:]}"
                if ids and rng.random() < 0.30:
                    prompt = re.sub(r"\b(deposit|inflows|balances|accounts|gradient|blue|green|growth)\b",
                                    lambda match: {
                                        "deposit": "depsoit", "inflows": "inflws", "balances": "balnces",
                                        "accounts": "acounts", "gradient": "graident", "blue": "blu",
                                        "green": "gren", "growth": "grwth",
                                    }[match[0].lower()], prompt, flags=re.I)
            if validation:
                prompt = f"In the handover workspace, {prompt[0].lower()}{prompt[1:]}"
            key = (dashboard, normalize_query(prompt))
            if key not in seen:
                seen.add(key)
                rows.append((dashboard, prompt, ids))
        yield name, rows
