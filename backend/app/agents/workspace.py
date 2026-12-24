"""Resolve and confirm a turn's business context before any report execution."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from app.agents.specialists import AGENTS, dashboard_for
from app.auth import can_access_customer, can_access_report
from app.schemas.assistant import AssistantQueryRequest
from app.services.banking_metrics import account_kind_for, metric_catalog
from app.services.context_resolver import ContextError, resolve_context
from app.services.credit_simulation import is_simulation_prompt
from app.services.custom_widgets import (
    BETWEEN,
    EXCLUDE_FILTER,
    FILTER,
    QUANTITY,
    WHERE,
    follows_threshold,
    view_syntax,
)
from app.services.interface_guide import explain_control
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

# The match consumes a complete identifier. Never accept a substring of a
# longer value or treat "CIF branch" / "RM performance" as an ID.
_REF = re.compile(
    r"(?<![\w-])(?P<kind>cif|customer number|account(?: number| no\.?)?|loan account|"
    r"rm(?: id)?|branch(?: code)?)\s*(?:[:=#]\s*|\s+)(?P<value>(?=[\w-]*\d)[a-z0-9_-]{1,64})(?![\w-])",
    re.I,
)
_NAMED_CODE = re.compile(
    r"(?<![\w-])(?P<kind>(?i:rm id|branch code))\s*(?:[:=#]\s*|\s+)"
    r"(?P<value>[A-Z][A-Z_-]{1,63})(?![\w-])"
)
_DEMO_REF = re.compile(r"(?<![\w-])DEMO-(CIF|AC|LN|RM)-\d+(?:-\d+)?(?![\w-])", re.I)
_ACCOUNT = re.compile(
    r"\b(?:this|that|selected|specific|which|one|individual|single) (?:loan |deposit )?account\b",
    re.I,
)
_PICKER = re.compile(
    r"(?:(?:please|pls) )?(?:(?:let me )?(?:choose|select|pick|switch|change)(?: to)? |show (?:my |the )?linked )"
    r"(?:(?:an?|one|the|my|another|different|linked|specific) )?(?:accounts?|accts?)"
    r"(?: or (?:all|every)(?: (?:customer )?accounts?)?)?[?.! ]*",
    re.I,
)

_GREETING = re.compile(
    r"^(?:hi+|hello+|hey+|good (?:morning|evening|afternoon))(?: there)?(?:[\s,.!?]+|$)",
    re.I,
)
_CAPABILITIES = re.compile(
    r"^(?:help|"
    r"(?:what|which) (?:can i ask|can you do|(?:metrics|reports|charts|questions|tools)(?: are available| can i ask| do you support)?)|"
    r"(?:show|list)(?: me)? (?:the )?available (?:metrics|reports))[?.! ]*$",
    re.I,
)


def _choice(label: str, prompt: str, **options) -> dict[str, str]:
    return {"label": label, "prompt": prompt, **options}


def visual_intent(prompt: str) -> bool:
    if re.search(
        r"\b(?:in chat|inline|without (?:a |the )?(?:chart|widget|dashboard)|chat only)\b",
        prompt,
        re.I,
    ):
        return False
    return bool(
        re.search(
            r"\b(?:charts?|graphs?|widgets?|dashboard|canvas|plot|visuali[sz]e|tables?|draw|reports?)\b"
            r"|\b(?:show|shw|display|render|load|open|create|build)\b(?!\s+(?:me\s+)?(?:how|why|what|whether)\b)",
            prompt,
            re.I,
        )
    )


def parse_references(prompt: str) -> tuple[str, dict[str, str]]:
    refs = {}

    def add(kind, value):
        if kind in refs and refs[kind] != value:
            raise ContextError("Choose one identifier for each scope.")
        refs[kind] = value
        return " "

    def named(match):
        word = match["kind"].lower().split()[0]
        kind = {"cif": "cif", "customer": "cif", "rm": "rm_id", "branch": "branch_code"}.get(
            word, "account_no"
        )
        value = match["value"]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return match[0]
        if synthetic := _DEMO_REF.fullmatch(value):
            category = {"CIF": "cif", "AC": "account_no", "LN": "account_no", "RM": "rm_id"}[
                synthetic[1].upper()
            ]
            if category != kind:
                # "for this account DEMO-CIF-001" contains an account focus
                # instruction followed by a standalone customer identifier.
                return match[0]
            value = value.upper()
        return add(kind, value)

    def demo(match):
        return add(
            {"CIF": "cif", "AC": "account_no", "LN": "account_no", "RM": "rm_id"}[match[1].upper()],
            match[0].upper(),
        )

    text = _DEMO_REF.sub(demo, _NAMED_CODE.sub(named, _REF.sub(named, prompt)))
    if re.search(
        r"(?i)(?:^|\b(?:for|use|switch to|select|change to|with)\s+)(?:cif|account number|customer number)"
        r"\s*[:=#]?\s+(?!branch\b|created\b|creation\b|status\b|and\b|or\b|is\b)[a-z_-]+(?:\s*$|[.?!,])"
        r"|\b(?:cif|account number|customer number)\s*[:=#]\s*[^ ]+|\bDEMO-(?:CIF|AC|LN|RM)-",
        text,
    ):
        raise ContextError("Enter one complete CIF or account number, including its digits.")
    # A standalone numeric string is an explicit CIF lookup. Names are never looked up.
    if re.fullmatch(r"\d{1,64}", text.strip()):
        text = add("cif", text.strip())
    return re.sub(r"\s+", " ", text).strip(" ,;:.?!"), refs


@dataclass
class Turn:
    body: AssistantQueryRequest
    demo: bool
    day: date
    refs: dict[str, str] = field(default_factory=dict)
    choices: list[dict[str, str]] = field(default_factory=list)
    periods: dict = field(default_factory=dict)
    presentation: str = "chat"
    message: str = ""
    masked_account: str = ""
    explicit_currency: str = ""
    account_selection: str | None = None
    verified_accounts: list[dict] = field(default_factory=list)
    auto_numeric: str = ""
    id_detection_note: str = ""

    def picker_requested(self, clean):
        return bool(_PICKER.fullmatch(clean)) and not self.body.metric_ids

    def offer_accounts(self, accounts, prompt="", *, kind="", one=False, metric=None):
        eligible = [a for a in accounts if not kind or a["kind"] == kind]
        choices = self._account_options(eligible, prompt)
        if one:
            choices = choices[1:]
        if not choices:
            self.ask("No eligible accounts are available for this reporting date.", [])
            return
        if metric and metric in DASHBOARD_ALL_WIDGETS[self.body.dashboard_id]:
            for option in choices:
                option["metric_id"] = metric
        self.account_selection = "one" if one else "one_or_all"
        if not eligible:
            self.ask("Only All Customer Accounts can cover this request.", choices)
            return
        subject = {"loan": "loan account", "deposit": "deposit account"}.get(kind, "account")
        self.ask(
            f"Select one {subject} to compare both periods."
            if one
            else f"Select a linked {subject} or all accounts.",
            choices,
        )

    def open_picker(self, clean):
        b = self.body
        if not b.cif and not self.refs.keys() & {"cif", "account_no"}:
            choices = (
                [_choice(f"Demo customer {n}", f"CIF DEMO-CIF-00{n} {clean}") for n in range(1, 6)]
                if self.demo
                else []
            )
            self.ask("Which customer should I use? Enter a CIF or account number.", choices)
            return
        if not self.demo and b.cif and not can_access_customer(b.cif):
            raise ContextError("No customer matched that identifier.", 404)
        self.resolve(clean, [], "NONE", validate_existing=True)
        if not self.message:
            self.offer_accounts(self.verified_accounts)

    def prepare(self) -> str:
        b = self.body
        # A greeting is not a request for the report catalog. Keep a question
        # following the greeting on the normal guarded path.
        prompt = _GREETING.sub("", b.prompt.strip(), count=1)
        if not b.metric_ids and not b.account_no:
            if not prompt and b.prompt.strip():
                self.message = "Hi! What would you like to check?"
                return ""
            if re.fullmatch(r"(?:thanks|thank you|thx|ty)[.!? ]*", prompt, re.I):
                self.message = "You're welcome!"
                return ""
            if help_text := explain_control(prompt):
                self.message = help_text
                return ""
        clean, self.refs = parse_references(prompt)
        if re.fullmatch(r"\d{1,64}", prompt.strip()) and not b.account_no:
            self.auto_numeric = prompt.strip()
        if b.account_no:
            if self.refs.get("account_no", b.account_no) != b.account_no:
                raise ContextError("Enter one account number.")
            self.refs["account_no"] = b.account_no
        if self.refs:
            clean = re.sub(
                r"\b(?:for|on|from|at|of|in|select|use|open|choose|switch to)\s*$",
                "",
                clean,
                flags=re.I,
            ).strip()
        if not self.picker_requested(clean) and re.search(
            r"\b(?:all (?:customer |linked )?accounts|clear account)\b", clean, re.I
        ):
            b.account_id = ""
        if re.search(r"\b(?:all branches|clear branch)\b", clean, re.I):
            b.branch_code = ""
        if re.search(r"\b(?:all currencies|clear currency)\b", clean, re.I):
            b.currency = ""
        if not re.search(
            r"\b(?:where|filter|excluding|except)\b|\bcurrency\s*(?:=|is\b|!=|<>)",
            view_syntax(clean),
            re.I,
        ) and not is_simulation_prompt(clean):
            if match := re.search(
                r"\b(?:MWK|USD|EUR|GBP|ZAR|INR)\b(?=\s+(?:accounts?|deposits?|loans?|inflows?)\b|\s*$)",
                clean,
                re.I,
            ):
                if not follows_threshold(view_syntax(clean[:match.start()])):
                    b.currency = self.explicit_currency = match[0].upper()
                    clean = (clean[:match.start()] + clean[match.end():]).strip()
        b.currency = b.currency.upper()
        if not clean and self.refs and len(b.conversation_history) >= 2:
            # Carry only the immediately preceding clarification over. Re-run
            # routing, permissions and lookup for the recovered question.
            question, answer = b.conversation_history[-2:]
            reply = answer.get("content", "").removeprefix("Synthetic Demo Data · ")
            paired = (
                (
                    reply.startswith("Which customer should I use?")
                    and self.refs.keys() & {"cif", "account_no"}
                )
                or (reply.startswith("Which relationship manager?") and "rm_id" in self.refs)
                or (reply.startswith("Which branch code") and "branch_code" in self.refs)
            )
            if paired and question.get("role") == "user" and answer.get("role") == "assistant":
                original = question.get("content", "")[:2000].strip()
                if original and not parse_references(original)[1]:
                    b.prompt = b.prompt + " " + original
                    b.conversation_history = b.conversation_history[:-2]
                    return self.prepare()
        if _CAPABILITIES.fullmatch(clean) and not b.metric_ids and not self.refs:
            catalog = metric_catalog()
            visible = [
                wid
                for wid in DASHBOARD_ALL_WIDGETS[b.dashboard_id]
                if self.demo or can_access_report(catalog[wid]["scope"], wid)
            ]
            titles = [catalog[wid]["title"] for wid in visible]
            self.message = (
                "Available reports include "
                + ", ".join(titles)
                + ". Ask a question here or request a chart to open the canvas."
                if titles
                else "Your role has no reports on this dashboard. You can still ask about banking concepts."
            )
            self.choices = [_choice(title, f"Show {title}") for title in titles[:6]]
        if not clean and not self.refs and not b.metric_ids:
            raise ContextError("Enter a question or choose a report.")
        return clean

    def refine(self, clean: str, ids: list[str]) -> str:
        clean = view_syntax(clean)
        # Replay only parsed predicates on the same visible report and date.
        # Never execute instructions or identifiers from the previous card.
        if len(ids) != 1 or not re.match(
            r"^(?:sort|rank|group by|(?:show )?(?:those|them|these|it)\b)", clean, re.I
        ):
            return clean
        if WHERE.search(clean) or any(
            rx.search(clean) for rx in (FILTER, EXCLUDE_FILTER, QUANTITY, BETWEEN)
        ):
            return clean
        previous = next(
            (
                item.get("view_prompt", "")[:2000]
                for item in reversed(self.body.active_widgets)
                if item.get("metric_id") == ids[0] and item.get("as_of_date") == str(self.day)
            ),
            "",
        )
        previous = view_syntax(previous)
        filters = []
        for pattern in (EXCLUDE_FILTER, FILTER, BETWEEN, QUANTITY):
            filters.extend(m.group(0) for m in pattern.finditer(previous))
            previous = pattern.sub(" ", previous)
        if filters:
            clean += " where " + " and ".join(filters)
        if len(clean) > 2000:
            raise ContextError("The combined filter is too long. Please simplify it.")
        return clean

    def context(self) -> dict[str, str]:
        b = self.body
        return {
            "cif": b.cif,
            "account_id": b.account_id,
            "masked_account": self.masked_account,
            "rm_id": b.rm_id,
            "branch_code": b.branch_code,
            "currency": b.currency,
        }

    def ask(self, message: str, choices=None):
        self.message, self.presentation = message, "clarify"
        if choices is not None:
            self.choices = choices

    def _lookup(self, kind: str, value: str):
        return resolve_context(kind, value, self.day, demo=self.demo)

    def _account_options(self, accounts, prompt):
        options = []
        for a in accounts:
            label = " · ".join(
                str(a[key])
                for key in ("masked_account", "product", "currency", "status")
                if a.get(key)
            )
            default = "Show loan position" if a["kind"] == "loan" else "Show accounts and balances"
            options.append(_choice(label, prompt or default, account_id=a["account_id"]))
        all_prompt = (
            _ACCOUNT.sub("all customer accounts", prompt)
            if prompt
            else "Show all customer accounts"
        )
        return [_choice("All Customer Accounts", all_prompt, account_id=""), *options]

    def resolve(self, clean: str, ids: list[str], credit: str, *, validate_existing: bool):
        b = self.body
        catalog = metric_catalog()
        scopes = {catalog[wid]["scope"] for wid in ids}
        customer = "customer" in scopes or (credit != "NONE" and not is_simulation_prompt(clean))
        customer_ref = self.refs.get("account_no") or self.refs.get("cif")
        if (
            not self.demo
            and b.cif
            and (customer or customer_ref)
            and not can_access_customer(b.cif)
        ):
            raise ContextError("No customer matched that identifier.", 404)
        if not self.demo and any(not can_access_report(catalog[wid]["scope"], wid) for wid in ids):
            raise ContextError(
                "Your role does not have access to one or more requested reports.", 403
            )

        details = {}
        if customer_ref:
            kind = "account_no" if self.refs.get("account_no") else "cif"
            if self.auto_numeric and customer_ref == self.auto_numeric and kind == "cif":
                cif_match = None
                acct_match = None
                try:
                    cif_match = self._lookup("cif", customer_ref)
                except ContextError as exc:
                    if exc.status_code != 404:
                        raise
                try:
                    acct_match = self._lookup("account_no", customer_ref)
                except ContextError as exc:
                    if exc.status_code != 404:
                        raise
                if cif_match and acct_match:
                    self.ask(
                        f"{customer_ref} matches both a CIF and an account number. Which one should I open?",
                        [
                            _choice(f"Open as CIF {customer_ref}", f"CIF {customer_ref}"),
                            _choice(f"Open as Account {customer_ref}", f"Account {customer_ref}"),
                        ],
                    )
                    return
                if acct_match:
                    kind = "account_no"
                    self.refs = {"account_no": customer_ref}
                    details = acct_match
                    self.id_detection_note = (
                        f"Identified {customer_ref} as an account number "
                        f"(linked to CIF {details['cust_no']})."
                    )
                elif cif_match:
                    kind = "cif"
                    details = cif_match
                    self.id_detection_note = (
                        f"Identified {customer_ref} as a CIF (not an account number)."
                    )
                else:
                    raise ContextError(
                        "That number did not match a unique CIF or account number.", 404
                    )
            else:
                details = self._lookup(kind, customer_ref)
            if self.refs.get("cif", details["cust_no"]) != details["cust_no"]:
                raise ContextError("The account does not belong to that CIF.", 409)
            if b.cif and b.cif != details["cust_no"] and not b.confirm_switch:
                self.message = (
                    "Switch to the new customer? This clears the current customer’s results."
                )
                self.presentation = "confirm"
                return
            if b.cif != details["cust_no"]:
                b.conversation_history = []
                b.previous_metric_ids = []
                b.active_widgets = []
                b.branch_code = b.rm_id = ""
                b.currency = self.explicit_currency
            b.cif, b.account_id = details["cust_no"], details.get("account_id", "")
        elif b.cif and (
            b.account_id
            or (customer and validate_existing)
            or self.picker_requested(clean)
            or _ACCOUNT.search(clean)
            or re.search(r"\b(?:choose|select|linked|switch) accounts?\b", clean, re.I)
        ):
            details = self._lookup("cif", b.cif)
        elif b.account_id and not b.cif:
            raise ContextError("Choose a customer before selecting an account.")
        if details:
            self.periods = details.get("available_periods", {})
            accounts = details["accounts"]
            self.verified_accounts = accounts
            if self.picker_requested(clean):
                if accounts:
                    self.offer_accounts(accounts)
                else:
                    self.ask("No linked accounts were found on this date.", [])
                return
            kinds = {kind for wid in ids if (kind := account_kind_for(wid))}
            kind = next(iter(kinds)) if len(kinds) == 1 else ("mixed" if kinds else "")
            metric = ids[0] if len(ids) == 1 else None
            if b.account_id:
                selected = next((a for a in accounts if a["account_id"] == b.account_id), None)
                if not selected:
                    # Refuse the stale selector. No report may run until the user
                    # chooses a scope verified for the new customer and date.
                    b.account_id = ""
                    if accounts:
                        self.offer_accounts(accounts, clean, kind=kind, metric=metric)
                    else:
                        self.ask("No linked accounts were found on this date.", [])
                    return
                self.masked_account = selected["masked_account"]
                if kind and selected["kind"] != kind:
                    self.offer_accounts(accounts, clean, kind=kind, metric=metric)
                    return
            elif accounts:
                needs_one = bool(_ACCOUNT.search(clean))
                if needs_one and len(accounts) == 1 and (not kind or accounts[0]["kind"] == kind):
                    b.account_id = accounts[0]["account_id"]
                    self.masked_account = accounts[0]["masked_account"]
                elif (
                    customer_ref
                    or needs_one
                    or re.search(r"\b(?:choose|select|linked|switch) accounts?\b", clean, re.I)
                ):
                    if needs_one:
                        self.offer_accounts(accounts, clean, kind=kind, metric=metric)
                        return
                    self.choices = self._account_options(accounts, "")
                    if not clean:
                        self.account_selection = "one_or_all"
            if not clean and not ids:
                prefix = (self.id_detection_note + " ") if self.id_detection_note else ""
                self.message = prefix + (
                    "Account selected. Ask about balances, transactions or loan position."
                    if b.account_id
                    else (
                        "Select a linked account or all accounts."
                        if accounts
                        else "Customer selected. No linked accounts were found on this date."
                    )
                )
                return
        if customer and not b.cif:
            choices = (
                [_choice(f"Demo customer {n}", f"CIF DEMO-CIF-00{n} {clean}") for n in (1, 2, 3)]
                if self.demo
                else []
            )
            self.ask("Which customer should I use? Enter a CIF or account number.", choices)
            return

        if "rm_id" in self.refs or (
            b.rm_id
            and (
                "relationship-manager" in scopes or re.search(r"\blinked customers\b", clean, re.I)
            )
        ):
            manager = self._lookup("rm_id", self.refs.get("rm_id", b.rm_id))
            b.rm_id = manager["rm_id"]
            if not clean or re.fullmatch(r"(?:show |list )?(?:linked )?customers", clean, re.I):
                self.message = f"{manager['rm_name']} selected. Choose a portfolio report or a linked customer."
                self.choices = [
                    _choice(
                        "RM portfolio",
                        "Show portfolio account status and portfolio deposit trend",
                        dashboard_id="rm",
                    )
                ]
                self.choices.extend(
                    _choice(
                        str(item["cust_no"]),
                        "CIF " + str(item["cust_no"]),
                        dashboard_id="customer-360",
                    )
                    for item in manager["customers"]
                )
                if manager.get("truncated"):
                    self.message += " Only the first 200 linked customers were checked."
                return
        elif (
            "relationship-manager" in scopes
            and not b.rm_id
            and all(catalog[i]["scope"] == "relationship-manager" for i in ids)
        ):
            choices = (
                [_choice(f"Demo manager {i}", f"RM ID DEMO-RM-0{i} {clean}") for i in (1, 2)]
                if self.demo
                else []
            )
            self.ask("Which relationship manager? Enter the RM ID.", choices)
            return
        if "branch_code" in self.refs:
            branch = self._lookup("branch_code", self.refs["branch_code"])
            b.branch_code = branch["branch_code"]
            if not clean:
                self.message = f"{branch['branch_name']} selected. Only reports with a supported branch filter will be available."
                return
        if re.search(r"\b(?:this|selected) branch\b", clean, re.I) and not b.branch_code:
            choices = (
                [
                    _choice(
                        code,
                        re.sub(
                            r"\b(?:this|selected) branch\b", "branch " + code, clean, flags=re.I
                        ),
                    )
                    for code in ("D01", "D02", "D03")
                ]
                if self.demo
                else []
            )
            self.ask("Which branch code should I use?", choices)
            return
        if ids:
            owners = {dashboard_for(wid, b.dashboard_id) for wid in ids}
            if b.dashboard_id not in owners and len(owners) == 1:
                owner = next(iter(owners))
                self.choices.append(
                    _choice(
                        "Open " + AGENTS[owner].name.removesuffix(" specialist"),
                        b.prompt,
                        dashboard_id=owner,
                    )
                )
        self.presentation = (
            "canvas"
            if (ids or credit != "NONE") and (visual_intent(clean) or b.metric_ids)
            else "chat"
        )

    def offer_periods(self, ids: list[str], datasets: dict):
        if not self.periods or not ids or any(d.get("rows") for d in datasets.values()):
            return
        if any(d.get("source") in {"unavailable", "unsupported"} for d in datasets.values()):
            return
        kind = {"c360-accounts": "deposit", "c360-loan-position": "loan"}.get(ids[0])
        if kind and (available := self.periods.get(kind)):
            subject = "accounts and balances" if kind == "deposit" else "loan position"
            self.choices.extend(
                _choice(day, f"Show {subject} as of {day}")
                for day in available[:3]
                if day != str(self.day)
            )
