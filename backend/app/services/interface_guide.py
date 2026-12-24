"""Offline directions for the visible interface. Never invoke an action or resolve bank data."""

import re
import unicodedata

# Shared with the standalone preview. Only an explicit help prefix AND a complete
# known control phrase qualify. Don't discard identifiers, numbers or extra clauses.
_LEAD = re.compile(
    r"^(?:(?:please|pls|plz|kindly|hey|hi) )?"
    r"(?:(?:can|could|would) (?:you|u) (?:please )?(?:tell|show) me )?"
    r"(?:where(?:s| to| is| are| do i| can i| can we| do we)?|"
    r"how (?:do i|can i|to|do we|can we)|help (?:me|with)|guide me to) "
)
_VERB = re.compile(r"^(?:find|locate|get to|open|access|use|see|view|go to|bring up|switch to|reach) ")
_ARTICLE = re.compile(r"^(?:the|an?) ")
_END = re.compile(r" (?:please|pls|plz)$")
_answers: list[str] = []
_aliases: dict[str, int] = {}


def _key(phrase: str) -> str:
    return phrase.lower().replace(" ", "").replace("-", "")


def _add(answer: str, variants: str) -> None:
    index = len(_answers)
    _answers.append(answer)
    for phrase in variants.split("|"):
        key = _key(phrase)
        if not key or _aliases.setdefault(key, index) != index:
            raise ValueError(f"Ambiguous control name {phrase!r}")


_add(
    "Open your profile menu at the top right and choose Settings.",
    "settings|my settings|my preferences|my profile|setting|setings|preferences|app settings|profile menu|avatar menu|user preferences|settings menu|profile settings|settings button",
)
_add(
    "Open your profile menu → Settings → Account. Staff sessions show assigned roles and session details when available.",
    "account settings|my account settings|my role|my roles|my permissions|my session details|my staff profile|staff profile|staff role|staff roles|roles|role|permissions|assigned roles|session expiry|session end|session details|data source",
)
_add(
    "Open your profile menu → Settings → Policy.",
    "policy|app policy|policy tab|privacy policy|security policy|data policy|policy settings|usage policy",
)
_add(
    "Open your profile menu and choose Log out to end a signed-in session.",
    "logout|log off|sign out|end my session|log out button|signout button",
)
_add(
    "On the staff sign-in page, select the keyboard icon to show the on-screen keyboard.",
    "keyboard icon|virtual keypad|on screen keyboard|virtual keyboard|onscreen keypad|screen keyboard|soft keyboard|login keyboard",
)
_add(
    "Open your profile menu → Settings → Appearance. Choose Light or Dark under Theme.",
    "appearance|theme|themes|change theme|change my theme|change the theme|theme settings|theme toggle|dark mode|light mode|switch themes|switch to dark mode|switch to light mode|turn off dark mode|switch to dark theme|switch to light theme|turn on dark mode|enable dark mode|disable dark mode",
)
_add(
    "Open your profile menu → Settings → Appearance. Choose Glass or Solid under Panels.",
    "glass mode|transparent mode|transparency|liquid glass|glass panels|solid panels|panel style|make panels transparent|turn off transparency",
)
_add(
    "Open your profile menu → Settings → Appearance → Background and choose a background.",
    "background|backgrounds|wallpaper|change background|change my background|change the background|change wallpaper|background settings",
)
_add(
    "Open your profile menu → Settings → Accessibility for High contrast, Larger text and Reduce motion.",
    "accessibility|accessibility settings|accessibility menu|a11y|high contrast|contrast|enable high contrast|larger text|increase font size|increase text size|make text bigger|font size|text size|reduce motion|reduced motion|disable animations|turn off animations|stop animations|motion settings",
)
_add(
    "Choose a dashboard beside Rumango. The available tabs depend on your access.",
    "switch tab|switch tabs|switch dashboards|change dashboard|change the dashboard|change my dashboard|change dashboards|change tabs|navigation|navigation bar|dashboard tabs|tabs|tab switcher",
)
for _tab, _names in {
    "Customer 360": "customer 360|customer360|customer",
    "RM": "rm|relationship manager",
    "CEO": "ceo|chief executive",
    "CFO": "cfo|chief financial officer",
    "Head of Business": "head of business|hob",
    "Marketing": "marketing",
    "Credit": "credit",
    "Branch / Agency": "branch|agency|branch agency",
}.items():
    _add(
        f"Choose {_tab} in the tabs beside Rumango if your role has access.",
        "|".join(
            f"{action}{name}{suffix}"
            for name in _names.split("|")
            for action, suffix in (
                ("", " tab"),
                ("", " dashboard"),
                ("switch to ", ""),
                ("switch to ", " tab"),
            )
        ),
    )
_add(
    "Open Dashboard specialists beside your profile and select a specialist to see what it can do. Use Back to return to the list.",
    "agents|agents menu|bot list|specialist menu|agent list|ai agents|bots|bot menu|specialists|specialist list|dashboard specialists|agent details|specialist details|agent capabilities|bot details",
)
_add(
    "Open Dashboard specialists and choose Check services when available in a staff session.",
    "service status|service health|check services|check service status|model status|agent status",
)
_add(
    "Select Show history at the top left. Search Past conversations and choose a chat to reopen it.",
    "sidebar|my chats|my history|my past conversations|my chat history|my previous chats|history|show history|past conversations|past chats|chat history|previous chats|old chats|old conversations|saved chats|conversation history|reopen a chat|search conversations|search chats|previous conversations",
)
_add(
    "Open Past conversations at the top left. Use Rename or Delete beside the chat and confirm your choice.",
    "rename chat|rename a chat|rename conversation|rename a conversation|delete chat|delete a chat|delete a conversation|delete conversation|remove a conversation",
)
_add(
    "Select New chat beside Tools to start a new conversation.",
    "new chat|start a chat|start a new chat|create a new chat|new conversation|start a new conversation|new chat button",
)
_add(
    "Use Chat and Canvas beside New chat to switch between the conversation and report workspace.",
    "chat view|chat mode|canvas|canvas view|canvas mode|workspace view|switch to canvas|switch to chat|hide canvas",
)
_add(
    "Select the date beside Tools, choose a reporting date and select Apply date.",
    "date picker|date button|reporting date picker|reporting date button|change date|change the date|change reporting date|set reporting date|change the reporting date|change report date|change the report date|report date selector|calendar button|date selector",
)
_add(
    "With an authorized customer selected, open Accounts. Choose a masked account or All Customer Accounts when offered.",
    "account picker|account selector|account menu|account selection|select account|change account selection|select all customer accounts|choose all customer accounts|account dropdown|accounts menu|select an account|choose an account|change the selected account|switch accounts|select all accounts|choose all accounts|all accounts option|select all customer accounts",
)
_add(
    "In a staff session, select an authorized customer and choose Profile beside Accounts. Restricted details require permission and an access purpose.",
    "customer profile|customer profile button|customer profile menu|customer profile panel|customer details panel|profile beside accounts",
)
_add(
    "Use Clear context beside the active selection to remove the current scope.",
    "clear context|clear the context|clear customer selection|reset context|remove customer selection|clear filters on context",
)
_add(
    "Open Reports beside the question box. Search by report title, then select a result or press Enter.",
    "reports|reports tab|reports dialog|reports window|report search box|report menu|reports menu|report list|reports list|report search|report browser|reports button|report catalog|report catalogue|report picker|report library|available reports|search reports|search for a report|add a report",
)
_add(
    "Use the send arrow beside the question box. While a request is running, use Stop to cancel it.",
    "question box|ask box|search bar|ask button|send button|stop button|send a question|ask a question|stop generation|cancel a query|stop a query|cancel a request",
)
_add(
    "Use Refine question when offered, edit the wording and send it again. Cancel edit restores the draft.",
    "refine question|refine my question|rephrase my question|edit my question|edit a question|cancel edit",
)
_add(
    "Expand Analysis & evidence below an answer when available to review the supporting information.",
    "analysis & evidence|analysis and evidence|evidence|sources panel|answer sources|supporting evidence|decision evidence|descriptive analysis|prescriptive analysis|verify an answer",
)
_add(
    "On Customer 360 or Credit, look for Credit assessment and Risk assessment once the relevant reports are loaded.",
    "credit assessment button|risk assessment button|assessment buttons|credit assessment tool|risk assessment tool",
)
_add(
    "In Canvas, use Open overview on an empty workspace or choose Reports to add individual reports.",
    "open overview|add a widget|add widgets|add a tile|add a chart|add a graph|add a table|add a report widget",
)
_add(
    "Use the widget’s move handle or Move earlier and Move later to reorder reports in Canvas.",
    "reorder widgets|move widgets|move a widget|move a chart|rearrange widgets|reorder reports|drag a widget",
)
_add(
    "Use Full width or Taller card on a widget to resize it. Maximize widget focuses one result and Show all widgets returns to the layout.",
    "full width|taller card|resize widgets|resize a widget|maximize widget|maximise widget|show all widgets|make a chart bigger|expand a widget",
)
_add(
    "Select a widget title to collapse or reopen it. Use Collapse all or Expand all to change the whole layout.",
    "collapse all|expand all|collapse all widgets|expand all widgets|collapse a widget|hide a widget",
)
_add(
    "Use Refresh report on the widget to request updated results.",
    "refresh button|refresh report|refresh a report|refresh a widget|reload a report",
)
_add(
    "Use Remove widget on a result to remove it from Canvas. To clear the workspace, ask “remove all widgets”.",
    "remove widget|remove widgets|remove a widget|remove all widgets|delete a widget|clear canvas|clear the canvas|clear all widgets",
)
_add(
    "On a report, select Table or Chart. In Chart view, use Chart type to pick the visualization.",
    "chart type|chart types|change chart type|change the chart type|switch to table|switch to chart|table view|chart view|graph view|show a chart|make a graph|visualization type",
)
_add(
    "Open Filter on the report, choose a field and operator, then enter a value. Use Clear filters to reset.",
    "filter|filters|report filters|filter rows|filter a report|filter a table|apply filters|clear filters|reset filters|filter button",
)
_add(
    "In Table view, select a column heading to sort by that field.",
    "sort|sort rows|sort columns|sort a table|sort a report|sort data|sort by column",
)
_add(
    "Open Customize on the widget to change the title, subtitle, header theme or visible fields. Use Save title for title edits.",
    "customize|customise|customize a widget|customize a chart|customise a chart|customization|customisation|customize widgets|customise a widget|rename a widget|rename a chart|change chart title|header theme|visible fields|hide columns|show columns",
)
_add(
    "Open Customize on the chart and choose a category axis and chart measure from the available fields.",
    "chart axis|category axis|chart measure|change the axis|change axes|change the measure|change chart measure|axis settings",
)
_add(
    "Open Customize on a chart and choose a swatch or custom color. For a group, ask “make all charts yellow” or “make all widgets red”.",
    "chart colors|chart colours|chart color|chart colour|color picker|colour picker|change chart color|change chart colour|change chart colors|change chart colours|recolor charts|recolour charts|color all charts|colour all charts|change widget colors|change widget colours|change the chart color|change the chart colour|change the color of a chart|change the colour of a chart|color my charts|colour my charts|color all widgets|colour all widgets|make all charts yellow|make all widgets red",
)
_add(
    "Open Customize on a chart and select a gradient preset or adjust its color stops and direction.",
    "gradient|gradients|gradient settings|gradient presets|color stops|colour stops|add a gradient|change gradient direction|gradient spread|gradient direction|remove a gradient|add a gradient stop",
)
_add(
    "Open Customize on the chart to toggle Labels, Legend or Grid. Smooth and Area depend on the chart type.",
    "chart labels|chart legend|chart grid|show labels|hide labels|show chart labels|show the legend|hide the legend|legend|grid lines|smooth lines|smooth a line|area fill",
)
_add(
    "Choose Customize on a chart. Use Sort for the order and Top to limit how many categories are displayed.",
    "sort a chart|sort the chart|sort chart|chart sorting|chart sort order|top n|top n selection|limit chart categories|sort a graph",
)
_add(
    "Open Customize on a report and use Reset to restore its display defaults.",
    "reset widget|reset a widget|reset a chart|reset chart settings|reset report settings|reset chart colors|reset chart colours",
)
_add(
    "Open Customize on a widget and use Table and card fields to choose columns. Currency and unit fields stay visible.",
    "table fields|table and card fields|customize columns|customise columns|select columns|show all columns|show fields|hide fields",
)
_add(
    "Open Report details on the widget to inspect report information.",
    "report details|report metadata|report information",
)
_add(
    "Choose Tools beside the date, then select a calculator from the Banking tools list.",
    "tools|tools menu|banking tools|toolbox|calculator|calculators|scenario tools|what if tools|scenario calculator",
)
_add(
    "In Tools, calculate a scenario and choose Use as baseline. Change inputs and calculate again to compare.",
    "baseline|use as baseline|compare scenarios|set a baseline|scenario comparison|what if comparison",
)
_add(
    "Open Checks on a report, choose a numeric field and expand a check to review the visible results.",
    "checks|report checks|data checks|quality checks|data quality checks|checks panel|checks button",
)

_CALCULATORS = {
    "Loan repayment schedule": "emi|amortization|amortisation|loan repayment|repayment schedule|loan instalment",
    "Early repayment": "prepayment|early payoff|loan prepayment",
    "Refinancing break-even": "refinance|refinancing|refinance break even",
    "Floating rate change": "floating rate|variable rate|rate shock",
    "Deposit maturity": "fixed deposit|term deposit|fd maturity",
    "Recurring savings": "regular savings|recurring deposit",
    "Savings goal": "savings target|goal savings",
    "Emergency fund runway": "emergency fund|cash buffer",
    "Debt to income": "dti|debt to income ratio",
    "Debt service coverage": "dscr|debt service coverage ratio",
    "Loan to value": "ltv|loan to value ratio",
    "Currency conversion and fees": "fx|currency conversion|foreign exchange|currency converter",
    "Teller reconciliation": "till reconciliation|teller balancing|till balancing",
    "Vault replenishment": "vault refill|vault top up",
    "Deposit runoff": "deposit run off|deposit outflow",
    "Collateral haircut": "collateral discount|haircut",
    "Provision coverage gap": "provision gap|provisioning gap|provision coverage",
}
for _label, _terms in _CALCULATORS.items():
    _add(
        f"Open Tools → {_label}. Enter the scenario inputs and choose Calculate.",
        _label
        + "|"
        + "|".join(
            form
            for term in [_label, *_terms.split("|")]
            for form in (f"{term} calculator", f"{term} tool", f"calculate {term}")
        ),
    )

_CHECKS = {
    "Missing cells": "missing values|blank cells|nulls",
    "Repeated rows": "duplicate rows|duplicates",
    "Unusual values": "outliers|unusual observations",
    "Negative values": "negative numbers|negative amounts",
    "Top-three concentration": "top three concentration|top 3 concentration",
    "Upper threshold": "upper limit|threshold",
    "Distribution": "value distribution|range and centre",
    "Currency subtotals": "currency reconciliation|currency breakdown",
}
for _label, _terms in _CHECKS.items():
    _step = " and enter an upper limit" if _label == "Upper threshold" else ""
    _add(
        f"Open Checks on the report, select a numeric field{_step}, then expand {_label} to review visible results.",
        "|".join(
            form
            for term in [_label, *_terms.split("|")]
            for form in (term, f"{term} check", f"check for {term}")
        ),
    )


def explain_control(text: str) -> str | None:
    """Return directions only for explicit questions about known controls."""
    if len(text) > 220:
        return None
    query = unicodedata.normalize("NFKC", text).lower().replace("’", "'")
    query = re.sub(r"[\s_,‐‑–—-]+", " ", query.replace("where's", "wheres")).strip(" .?!")
    prefix = _LEAD.match(query)
    if not prefix:
        return None
    subject = _END.sub("", query[prefix.end() :])
    for phrase in (subject, _VERB.sub("", subject)):
        for candidate in (phrase, _ARTICLE.sub("", phrase)):
            index = _aliases.get(_key(candidate))
            if index is not None:
                return _answers[index]
    return None


def preview_guide() -> dict:
    """Export the same closed vocabulary and grammar for offline HTML."""
    return {
        "lead": _LEAD.pattern,
        "verb": _VERB.pattern,
        "article": _ARTICLE.pattern,
        "end": _END.pattern,
        "aliases": _aliases.copy(),
        "answers": _answers.copy(),
    }
