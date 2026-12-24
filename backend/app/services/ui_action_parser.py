"""Parse natural-language UI customization, coloring, layout, and navigation commands."""

from __future__ import annotations

import re
from colorsys import hls_to_rgb
from typing import Any
from unicodedata import normalize

# Pure monochrome neutral defaults live in the UI. Named colors apply only on explicit user request.
COLOR_MAP: dict[str, str] = {
    "red": "#dc2626",
    "crimson": "#b91c1c",
    "scarlet": "#dc2626",
    "ruby": "#be123c",
    "maroon": "#7f1d1d",
    "burgundy": "#881337",
    "coral": "#f97316",
    "rose": "#e11d48",
    "pink": "#db2777",
    "magenta": "#c026d3",
    "fuchsia": "#a21caf",
    "purple": "#7c3aed",
    "violet": "#6d28d9",
    "lavender": "#8b5cf6",
    "indigo": "#4f46e5",
    "blue": "#2563eb",
    "royal blue": "#1d4ed8",
    "navy": "#1e3a8a",
    "sky": "#0284c7",
    "sky blue": "#0284c7",
    "cobalt": "#1d4ed8",
    "cyan": "#0891b2",
    "aqua": "#06b6d4",
    "turquoise": "#0d9488",
    "teal": "#0f766e",
    "green": "#16a34a",
    "emerald": "#059669",
    "forest": "#166534",
    "mint": "#10b981",
    "lime": "#65a30d",
    "olive": "#4d7c0f",
    "yellow": "#ca8a04",
    "gold": "#b45309",
    "amber": "#d97706",
    "orange": "#ea580c",
    "bronze": "#92400e",
    "brown": "#78350f",
    "black": "#09090b",
    "charcoal": "#27272a",
    "slate": "#475569",
    "gray": "#52525b",
    "grey": "#52525b",
    "silver": "#a1a1aa",
    "white": "#f4f4f5",
    "steel blue": "#4682b4",
    "dodger blue": "#1e90ff",
    "hot pink": "#ff69b4",
    "sea green": "#2e8b57",
    "rebecca purple": "#663399",
    "rebeccapurple": "#663399",
    "salmon": "#fa8072",
    "orchid": "#da70d6",
    "plum": "#dda0dd",
    "khaki": "#f0e68c",
    "beige": "#f5f5dc",
    "peach": "#ffdab9",
    "ice blue": "#bde9fa",
    "monochrome": "#18181b",
    "mono": "#18181b",
    "grayscale": "#3f3f46",
    "greyscale": "#3f3f46",
    "tangerine": "#f97316",
    "lemon": "#eab308",
    "chartreuse": "#84cc16",
    "jade": "#059669",
    "sage": "#6b8e78",
    "azure": "#0ea5e9",
    "cerulean": "#0284c7",
    "midnight": "#1e1b4b",
    "periwinkle": "#818cf8",
    "copper": "#b45309",
    "chocolate": "#7c2d12",
    "graphite": "#3f3f46",
    "cream": "#fef3c7",
    "ivory": "#f5f5f4",
}

GRADIENT_PRESETS: dict[str, list[str]] = {
    "sunset": ["#1e1b4b", "#be123c", "#f97316", "#facc15"],
    "sunrise": ["#7c2d12", "#ea580c", "#fbbf24", "#fef3c7"],
    "ocean": ["#0f172a", "#1d4ed8", "#0891b2", "#5eead4"],
    "aurora": ["#0f766e", "#10b981", "#38bdf8", "#8b5cf6"],
    "forest": ["#052e16", "#166534", "#10b981", "#a3e635"],
    "fire": ["#450a0a", "#dc2626", "#f97316", "#fde047"],
    "ember": ["#450a0a", "#b91c1c", "#ea580c", "#fbbf24"],
    "plasma": ["#0d0887", "#7e03a8", "#cc4778", "#f89540", "#f0f921"],
    "viridis": ["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"],
    "rainbow": ["#dc2626", "#ea580c", "#eab308", "#16a34a", "#2563eb", "#7c3aed"],
    "spectrum": ["#ef4444", "#f97316", "#facc15", "#22c55e", "#06b6d4", "#6366f1", "#a855f7"],
    "pastel": ["#fca5a5", "#fdba74", "#fde68a", "#86efac", "#93c5fd", "#c4b5fd"],
    "ice": ["#1e3a8a", "#0284c7", "#38bdf8", "#e0f2fe"],
    "twilight": ["#0f172a", "#312e81", "#6d28d9", "#db2777"],
    "tropical": ["#0f766e", "#06b6d4", "#84cc16", "#facc15", "#f97316"],
    "berry": ["#4c0519", "#9f1239", "#db2777", "#c084fc"],
    "copper": ["#451a03", "#92400e", "#d97706", "#fcd34d"],
    "corporate": ["#0f172a", "#1e3a8a", "#0284c7", "#64748b"],
    "slate": ["#09090b", "#334155", "#64748b", "#cbd5e1"],
    "midnight": ["#020617", "#1e1b4b", "#3730a3", "#818cf8"],
}
GRADIENT_PRESETS_ALT = "|".join(sorted((re.escape(k) for k in GRADIENT_PRESETS), key=len, reverse=True))

COLOR_NAMES_ALT = "|".join(sorted((re.escape(k) for k in COLOR_MAP), key=len, reverse=True))
COMMAND_TYPOS = {
    "gradiant": "gradient", "gradent": "gradient", "gredient": "gradient", "graident": "gradient",
    "grdient": "gradient", "grdnt": "gradient", "gradint": "gradient", "gardient": "gradient", "grad": "gradient",
    "chrat": "chart", "chrt": "chart", "wigdet": "widget", "widgit": "widget",
    "chrts": "charts", "chrats": "charts", "wigdets": "widgets", "widgits": "widgets",
    "widgts": "widgets", "widgtes": "widgets", "widjets": "widgets", "grphs": "graphs",
    "graps": "graphs", "grahps": "graphs", "chatrts": "charts", "chartz": "charts",
    "horizonal": "horizontal", "horzontal": "horizontal", "verticle": "vertical", "diaganol": "diagonal",
    "depsit": "deposit", "depsoit": "deposit", "desposit": "deposit", "diposit": "deposit",
    "desposits": "deposits", "dep": "deposit", "inlfow": "inflow", "inflw": "inflow",
    "inflws": "inflows", "inlfows": "inflows", "inflwos": "inflows", "outlfow": "outflow", "acount": "account",
    "acounts": "accounts", "accnts": "accounts", "laon": "loan", "laons": "loans",
    "balnce": "balance", "balnces": "balances", "balnc": "balance",
    "reveuene": "revenue", "revnue": "revenue", "dormnt": "dormant", "brnches": "branches",
    "grwth": "growth", "scoer": "score", "presciptive": "prescriptive",
    "custmr": "customer", "custmer": "customer", "waht": "what", "wht": "what", "tenrue": "tenure",
    "plz": "please", "pls": "please", "plse": "please", "shw": "show",
}
STYLE_TYPOS = {
    "chnage": "change", "chng": "change", "chage": "change", "chagne": "change",
    "grph": "graph", "grahp": "graph", "grapgh": "graph", "grapghs": "graphs",
    "lnie": "line", "lne": "line", "brchart": "bar chart",
    "tabluar": "tabular", "tabel": "table", "tabels": "tables", "dounut": "donut",
    **{
        kind + noun: kind + " " + noun
        for kind in ("bar", "line", "pie", "donut", "combo", "stacked")
        for noun in ("chart", "charts", "graph", "graphs")
    },
    "yelllow": "yellow", "yello": "yellow", "yellwo": "yellow", "yelloo": "yellow",
    "nw": "now", "allofthem": "all of them", "allofthese": "all of these",
    "allofthose": "all of those", "everysingleone": "every single one",
    **{
        prefix.replace(" ", "") + noun: prefix + " " + noun
        for noun in ("widget", "graph", "chart", "plot", "panel", "card", "tile", "visual")
        for prefix in ("every", "each")
    },
    **{
        prefix.replace(" ", "") + noun: prefix + " " + noun
        for noun in ("widgets", "graphs", "charts", "plots", "panels", "cards", "tiles", "visuals")
        for prefix in ("all", "all the", "all of the", "all my")
    },
    "blu": "blue", "bluu": "blue", "gren": "green", "grean": "green", "yelow": "yellow",
    "yellw": "yellow", "purpel": "purple", "pruple": "purple", "purpl": "purple",
    "ornage": "orange", "organge": "orange", "turqoise": "turquoise", "magneta": "magenta",
}
RGB_RE = r"rgba?\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}(?:\s*,\s*(?:0|1|0?\.\d+))?\s*\)"
HSL_RE = r"hsla?\(\s*-?\d{1,5}\s*,\s*\d{1,3}%\s*,\s*\d{1,3}%(?:\s*,\s*(?:0|1|0?\.\d+))?\s*\)"
COLOR_VALUE_RE = rf"(#(?:[0-9a-f]{{6}}|[0-9a-f]{{3}})\b|{RGB_RE}|{HSL_RE}|\b(?:{COLOR_NAMES_ALT})\b)"

DASHBOARD_ALIASES: list[tuple[str, str]] = [
    (r"\b(?:customer\s*360|c360|customer view|home)\b", "customer-360"),
    (r"\b(?:head\s+of\s+business|hob|commercial)\b", "head-of-business"),
    (r"\b(?:branches\s*(?:&|and)\s*inflows?|agency\s+banking|agency|agb|agent network)\b", "agency-banking"),
    (r"\b(?:credit\s+dashboard|credit\s+risk|credit\s+tab|credit\s+view|^credit$)\b", "credit"),
    (r"\b(?:relationship\s+manager|\brm\b)\b", "rm"),
    (r"\b(?:marketing|growth\s+tab|mkt)\b", "marketing"),
    (r"\b(?:ceo|executive)\b", "ceo"),
    (r"\b(?:cfo|finance\s+tab|treasury)\b", "cfo"),
]

# Keywords that map natural-language targets to existing widget IDs or title substrings
TARGET_KEYWORDS: list[tuple[str, list[str]]] = [
    ("loan repayment", ["c360-loan-repayment", "rm-loan-repayment"]),
    ("repayment", ["c360-loan-repayment", "rm-loan-repayment", "hob-active-loans"]),
    ("loan position", ["c360-loan-position"]),
    ("active loan", ["hob-active-loans"]),
    ("loan trend", ["rm-loan-trend"]),
    ("loans financed", ["crd-loans-branch"]),
    ("loan", ["c360-loan-position", "c360-loan-repayment", "rm-loan-trend", "crd-loans-branch"]),
    ("revenue", ["c360-revenue", "hob-revenue-kpis", "cfo-income-mix"]),
    ("income mix", ["cfo-income-mix"]),
    ("fee mix", ["cfo-income-mix"]),
    ("net position", ["c360-net-position"]),
    ("month-end", ["c360-month-end"]),
    ("month end", ["c360-month-end"]),
    ("deposit trend", ["rm-deposit-trend", "hob-deposit-trend", "mkt-deposit-growth"]),
    ("deposit mix", ["mkt-deposit-mix"]),
    ("deposit growth", ["mkt-deposit-growth"]),
    ("deposit inflow", ["agb-top-inflow", "agb-inflow-by-account-currency"]),
    ("branch deposit", ["agb-branch-deposits"]),
    ("deposit", ["c360-month-end", "mkt-deposit-mix", "mkt-deposit-growth", "agb-branch-deposits"]),
    ("account stat", ["rm-account-stats", "mkt-retail-status"]),
    ("retail status", ["mkt-retail-status"]),
    ("account", ["c360-accounts", "rm-account-stats", "mkt-retail-status"]),
    ("cash flow", ["c360-txn-volume", "c360-last-30"]),
    ("transaction volume", ["c360-txn-volume"]),
    ("last 30", ["c360-last-30"]),
    ("30-day", ["c360-last-30"]),
    ("digital", ["c360-digital-channels"]),
    ("channel", ["c360-digital-channels"]),
    ("product", ["c360-products"]),
    ("cross-border", ["c360-cross-border"]),
    ("cross border", ["c360-cross-border"]),
    ("delinquency", ["c360-delinquency"]),
    ("credit utilisation", ["c360-credit-utilisation"]),
    ("credit utilization", ["c360-credit-utilisation"]),
    ("cost to income", ["ceo-cost-income"]),
    ("cost-to-income", ["ceo-cost-income"]),
    ("yoy", ["ceo-yoy-pnl"]),
    ("mtd", ["cfo-mtd-pnl"]),
    ("p&l", ["ceo-yoy-pnl", "cfo-mtd-pnl"]),
    ("pnl", ["ceo-yoy-pnl", "cfo-mtd-pnl"]),
    ("profit", ["cfo-branch-profit", "ceo-yoy-pnl", "cfo-mtd-pnl"]),
    ("top branch", ["ceo-top-branches"]),
    ("top 5", ["ceo-top-branches"]),
    ("bottom branch", ["ceo-bottom-branches"]),
    ("bottom 5", ["ceo-bottom-branches"]),
    ("npl", ["ceo-npl-segment", "crd-npl-branch"]),
    ("arrear", ["crd-arrears-branch"]),
    ("exposure", ["ceo-large-exposure"]),
    ("gl", ["cfo-gl-summary"]),
    ("inflow", ["agb-top-inflow", "c360-txn-volume"]),
    ("customer growth", ["mkt-customer-growth"]),
    ("profile", ["c360-profile"]),
]


def resolve_color(raw: str) -> str | None:
    token = raw.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}|#[0-9a-f]{6}", token):
        if len(token) == 4:
            return f"#{token[1]*2}{token[2]*2}{token[3]*2}"
        return token
    if re.fullmatch(RGB_RE, token):
        channels = [int(value) for value in re.findall(r"\d+", token)[:3]]
        if all(channel <= 255 for channel in channels):
            return "#" + "".join(f"{channel:02x}" for channel in channels)
    if re.fullmatch(HSL_RE, token):
        hue, saturation, lightness = map(int, re.findall(r"-?\d+", token)[:3])
        if saturation <= 100 and lightness <= 100:
            channels = hls_to_rgb((hue % 360) / 360, lightness / 100, saturation / 100)
            return "#" + "".join(f"{round(channel * 255):02x}" for channel in channels)
    return COLOR_MAP.get(token)


# Recognize a *complete* canvas instruction before generic data verbs and
# clause splitting. "Show all widgets in red" changes existing content.
# "Show loans in red" must still go through report selection and permission checks.
_SURFACE = r"(?:chart|graph|plot|widget|card|panel|tile|visual)"
_STYLE_VERB = r"(?:show|display|render|give|make|turn|set|change|paint|dye|tint|recolou?r|colou?r|highlight|shade|switch|apply|use)"
_STYLE_LEAD = re.compile(
    r"(?:(?:sure|yes|yeah|yep|ok(?:ay)?|please|kindly|now|then|also|instead|"
    r"(?:can|could|would|will) (?:you|u))[\s,.!]+){0,5}"
)
_STYLE_END = re.compile(r"(?:[, ]+(?:now|instead|please|thanks|again|this time)){0,3}[.!?]*$")
_COLOR_TARGET = re.compile(
    r"(?P<previous>them|those|these|(?:these|those) ones)"
    r"|(?P<latest>it|this|that|this one|that one|(?:the )?(?:last|latest|current)|"
    rf"(?:the |this |that )?(?:(?:last|latest|current|selected) )?(?:{_SURFACE}|one))"
    r"|everything|all|(?:all |all of |each of )(?:them|those|these)|(?:them|these|those) all"
    r"|(?:the )?(?:whole|entire) (?:board|canvas|dashboard)"
    rf"|(?:(?:all|each|every)(?: of)? )?(?:(?:the|my|our|these|those|visible|open|current) ){{0,3}}{_SURFACE}s"
    rf"|(?:all|each|every)(?: single)? (?:{_SURFACE}|one)(?: of them)?"
)
_COLOR_END = re.compile(rf" (?P<value>{COLOR_VALUE_RE})(?: colou?r)?$")
_COLOR_START = re.compile(rf"(?P<value>{COLOR_VALUE_RE}) (?:to |for |on |across )?")
# Only segment run-together words when the *whole command* is a visual
# verb, a closed target and a known color. Never split report identifiers.
_JOINED_COLOR = re.compile(
    rf"(?P<verb>{_STYLE_VERB})(?P<target>it|them|these|those|all(?:of)?them|"
    rf"all(?:of)?(?:the|my)?{_SURFACE}s|(?:each|every)(?:single)?{_SURFACE})"
    rf"(?:to|in|as)?(?P<color>{COLOR_NAMES_ALT})"
)


def _style_text(text: str) -> str:
    text = normalize("NFKC", text).lower().strip()
    text = re.sub(r"\s*(?:=>|->|:|→)\s*", " ", text)
    text = re.sub(r"(?<=[a-z])[-_]+(?=[a-z])|\.{2,}", " ", text)
    text = re.sub(
        r"\b[a-z]+\b",
        lambda m: STYLE_TYPOS.get(m[0], COMMAND_TYPOS.get(m[0], m[0])),
        text,
    )
    text = _STYLE_END.sub("", _STYLE_LEAD.sub("", " ".join(text.split()), count=1)).strip()
    if match := _JOINED_COLOR.fullmatch(text):
        target = STYLE_TYPOS.get(match["target"], match["target"])
        text = f"{match['verb']} {target} {match['color']}"
    return text


def _declined_style(text: str) -> bool:
    # Do not apply a positive fragment of "don't make them red" or
    # "all charts except NPL". A report filter such as "exclude fees" is data.
    if not re.search(r"\b(?:do(?:n['’]?t| not)|never|not|except|excluding|without|but)\b", text, re.I):
        return False
    command = _style_text(text)
    return bool(
        re.search(
            rf"\b(?:{_SURFACE}s?|them|those|these|this|that|it|everything|all in|"
            r"make|change|turn|set|tint|shade|dye|colou?rs?|paint|recolou?r)\b", command
        )
        and re.search(rf"\b(?:colou?rs?|paint|recolou?r|gradients?|palettes?)\b|{COLOR_VALUE_RE}", command)
    )


def _canvas_color(text: str, active: list[dict[str, str]] | None) -> dict[str, Any] | None:
    text = _style_text(text)
    verb = re.match(rf"({_STYLE_VERB}) (?:me )?", text)
    body = text[verb.end():] if verb else text
    if hit := _COLOR_END.search(body):
        target = re.sub(r" (?:in|to|as|with|into|using|to be)$", "", body[:hit.start()])
    elif hit := _COLOR_START.match(body):
        target = body[hit.end():]
    elif verb and verb[1] not in {"show", "render", "display", "give"} and (
        hit := re.fullmatch(rf"(?P<value>{COLOR_VALUE_RE})", body)
    ):
        target = "it"
    else:
        return None
    name = hit["value"]
    color = resolve_color(name)
    if not color:
        return None
    target = re.sub(r"^(?:the )?colou?rs? (?:of|for|on) | (?:the )?colou?rs?$", "", target)
    target = re.sub(r" (?:on|in) (?:my |this |the )?(?:dashboard|canvas|board|screen|tab)$", "", target)
    match = _COLOR_TARGET.fullmatch(target)
    kind = None
    ids = []
    if not match:
        # A named report after 'show' is still a data request. Style verbs
        # bind only to a visible, named tile. Never guess the last tile.
        if not verb or verb[1] in {"show", "render", "display", "give"}:
            return None
        if re.search(r"\b(?:series|background|gradient|palette|bars?|lines?|donut|pie|table)\b", target):
            return None
        plural = bool(re.match(r"^(?:all|every|each) ", target))
        key = re.sub(r"^(?:(?:only|all|every|each|of|the) ){1,4}", "", target)
        key = re.sub(rf" {_SURFACE}s?$", "", key).strip('"')
        named = [w for w in active or [] if _style_text(w.get("title", "")) == key]
        aliases = next((keys for alias, keys in TARGET_KEYWORDS if alias == key), [])
        if not named and not aliases:
            # A specific but unmatched widget must never fall back to
            # editing the most recent one or to a dashboard-wide change.
            if not re.fullmatch(rf"[\w .'\-]+ {_SURFACE}s?", target) or re.search(
                r"\b(?:bar|line|pie|donut|series|area|stacked|and|then)\b", target
            ):
                return None
        tiles = named or [w for w in active or [] if (w.get("metric_id") or w.get("id")) in aliases]
        ids = [w.get("tile_id") or w["id"] for w in tiles if w.get("tile_id") or w.get("id")]
        if not plural and len(ids) != 1:
            ids = []
        scope, subject = "widgets", "the selected widgets" if plural else "the selected widget"
    elif match["latest"]:
        scope, subject = "latest", "the current widget"
    elif match["previous"]:
        scope, kind, subject = "all", "previous", "the previous selection"
    elif re.search(r"\b(?:chart|graph|plot)s?\b", target):
        scope, kind, subject = "all", "charts", "all charts"
    else:
        scope, kind, subject = "all", "widgets", "all widgets"
    if name in {"monochrome", "mono", "grayscale", "greyscale"} and kind:
        return {"type": "reset_colors", "target_kind": kind, "label": f"Reset colors for {subject}"}
    return {
        "type": "set_all_colors" if kind else "set_widget_color",
        "scope": scope,
        **({"target_kind": kind} if kind else {}),
        "target_ids": ids,
        "color": color,
        "color_name": name,
        "label": f"Set {subject} to {name}",
    }


# Match a *destination* at the end. In "change bar charts to line charts"
# the first view is a filter, never the requested output.
_VIEW_NAMES = {
    "horizontal-bar": r"horizontal(?: bars?)?|sideways bars?",
    "stacked-bar": r"stacked(?: bars?)?",
    "combo": r"combos?|combination|combined|(?:bars? (?:and|&|\+) lines?|lines? (?:and|&|\+) bars?)(?: combo)?",
    "donut": r"donuts?|doughnuts?|pies?",
    "line": r"lines?",
    "bar": r"(?:vertical )?bars?|columns?",
    "table": r"tables?|tabular|ledger|grid view",
}
_VIEW = "(?:" + "|".join(_VIEW_NAMES.values()) + ")"
_VIEW_NOUN = r"(?:charts?|graphs?|plots?|views?|format)"
_VIEW_END = re.compile(rf"(?:^| )(?P<view>{_VIEW})(?: {_VIEW_NOUN})?$")
_VIEW_START = re.compile(rf"^(?:a |an )?(?P<view>{_VIEW})(?: {_VIEW_NOUN})? (?:on|for|across) ")
_SOURCE = re.compile(rf"\b(?P<view>{_VIEW}) (?P<noun>{_SURFACE}s?)$")
_VIEW_VERB = re.compile(
    r"^(change|switch|convert|transform|turn|make|render|set|use|view|show|display|give|"
    r"replace|flip|format|update|swap|put|draw|plot|apply) "
)
_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
_ORDINAL = re.compile(r"#?(\d{1,2})(?:st|nd|rd|th)?")


def _view_name(view: str) -> str:
    return next(name for name, rule in _VIEW_NAMES.items() if re.fullmatch(rule, view))


def _tile_ids(widgets: list[dict[str, str]]) -> list[str]:
    ids = [w.get("tile_id") or w.get("id") for w in widgets]
    return list(dict.fromkeys(ids)) if all(ids) else []


def _view_selection(target: str, widgets: list[dict[str, str]], plural: bool) -> list[str]:
    # Try an exact title before splitting conjunctions, e.g. Profit and Loss.
    def named(key: str) -> list[str]:
        key = re.sub(r"^(?:the |my |our )", "", key)
        key = re.sub(rf" {_SURFACE}s?$", "", key).strip('"')
        if not key:
            return []
        matches = [w for w in widgets if _style_text(w.get("title", "")) == key]
        if not matches:
            aliases = next((ids for word, ids in TARGET_KEYWORDS if word == key), [])
            matches = [w for w in widgets if (w.get("metric_id") or w.get("id")) in aliases]
        return _tile_ids(matches) if plural or len(matches) == 1 else []

    if matched := named(target):
        return matched
    keys = re.split(r"\s*(?:,\s*(?:and\s+)?|\band\b|\s+&\s+)\s*", target)
    ids = []
    for key in keys:
        ordinal = re.sub(rf"\b(?:the|{_SURFACE}s?|ones?|number|no)\b", "", key).strip()
        if ordinal in _ORDINALS:
            position = _ORDINALS.index(ordinal) + 1
        elif digit := _ORDINAL.fullmatch(ordinal):
            position = int(digit[1])
        elif ordinal == "last":
            position = len(widgets)
        elif matches := named(key):
            ids.extend(matches)
            continue
        else:
            return []
        if not 1 <= position <= len(widgets):
            return []
        selected = _tile_ids([widgets[position - 1]])
        if not selected:
            return []
        ids.extend(selected)
    return list(dict.fromkeys(ids))


def _canvas_chart_type(text: str, active: list[dict[str, str]] | None) -> dict[str, Any] | None:
    """Return None for data, {} for clarification, or a bounded display action."""
    command = _style_text(text)
    verb = _VIEW_VERB.match(command)
    data_verb = verb and verb[1] in {"show", "display", "render", "view", "give", "draw", "plot"}
    body = command[verb.end():] if verb else command
    body = body.removeprefix("me ")
    if re.match(r"(?:a |an )?(?:custom )?(?:chart|widget|table|view|graph) (?:of|for|with) ", body):
        return None
    if re.search(r"\b(?:do(?:n['’]?t| not)|never|not|except|excluding|exclude|without|but|apart from|leave out)\b", command):
        if re.search(rf"\b{_VIEW}\b", command) and (
            re.search(r"\b(?:change|switch|convert|turn|make|set|replace|use|transform)\b", command)
            or re.search(rf"\b(?:all|every|each|the) (?:{_VIEW} )?{_SURFACE}s?\b", body)
        ):
            return {}
        return None
    if hit := _VIEW_START.match(body):
        target = body[hit.end():]
        if not re.search(rf"\b(?:{_SURFACE}s?|it|them|those|these|this|that|all)\b", target):
            return None
    elif hit := _VIEW_END.search(body):
        target = body[:hit.start()]
        target = re.sub(r"(?:^| )(?:a|an|the)$", "", target)
        target = re.sub(r"(?:^| )(?:to|into|as|in|with|using|to be|like|to use|to show)$", "", target)
        if not target:
            if not verb or data_verb:
                return None
            target = "it"
    else:
        # Never mistake an unsupported destination for the source type.
        if verb and not data_verb and re.search(
            rf"\b(?:{_SURFACE}s?|it|them|those|these) (?:to|as|into) "
            r"(?:.+ (?:charts?|graphs?|plots?)|(?:a |an )?(?:heat ?maps?|scatter|spider|radar|bubble|area|histograms?))$",
            body,
        ):
            return {}
        return None
    if not verb and not re.search(
        rf"\b(?:{_SURFACE}s?|it|those|them|these|tables?|bars?|lines?)\b", target
    ):
        return None
    target = re.sub(r"^(?:the )?(?:chart |graph )?type (?:of|for|on) ", "", target)
    target = re.sub(r" (?:on|in) (?:my |this |the )?(?:dashboard|canvas|board|screen|tab)$", "", target)
    target = re.sub(r"^(?:just |only )", "", target)
    target = re.sub(r" (?:view )?types?$", "", target)
    target = re.sub(r" (?:chart|graph) view$", "", target)
    # A second instruction should be parsed separately, including the case
    # "show fees and then change it to bars" after a new report is returned.
    if re.search(r"(?:\b(?:and|then|also)\b|[,;])\s*(?:show|change|switch|make|turn|set|convert|render|use|display|hide|color|colour|open)\b", target):
        return None
    source = None
    if src := re.search(rf"(?:^| )from (?:a |an )?({_VIEW})(?: {_VIEW_NOUN})?$", target):
        source = _view_name(src[1])
        target = target[:src.start()] or "it"
    elif src := _SOURCE.search(target):
        source = _view_name(src["view"])
        target = target[:src.start()] + src["noun"]
    elif src := re.fullmatch(rf"((?:(?:all|of|the|every|each|my) )*)({_VIEW})", target):
        source = _view_name(src[2])
        target = src[1] + ("widgets" if source == "table" else "charts")
    match = _COLOR_TARGET.fullmatch(target)
    ordinal = re.match(rf"(?:the |all |my )?(?:{'|'.join(_ORDINALS)}|#?\d+|{_SURFACE}s?)\b", target)
    if not match and (data_verb or not verb) and not ordinal:
        return None
    charts = bool(re.search(r"\b(?:chart|graph|plot)s?\b", target))
    visible = active or []
    if source:
        visible = [w for w in visible if w.get("display_type") == source]
    if charts and any(w.get("display_kind") for w in active or []):
        visible = [w for w in visible if w.get("display_kind") == "chart"]
    if active and not visible:
        return {}
    ids = []
    kind = None
    if match and match["previous"]:
        scope, kind = "all", "previous"
    elif match and match["latest"]:
        scope = "latest"
        if source and len(visible) > 1 and re.fullmatch(rf"(?:the )?{_SURFACE}", target):
            return {}
        explicit = source or charts or re.search(r"\b(?:last|latest)\b", target)
        if explicit and visible and any(w.get("display_kind") for w in active or []):
            scope, ids = "widgets", _tile_ids([visible[-1]])
    elif match:
        scope, kind = "all", "charts" if charts else "widgets"
    else:
        plural = bool(re.match(r"^(?:all|every|each) ", target))
        key = re.sub(r"^(?:(?:all|every|each|of|the|my|our) ){1,4}", "", target)
        scope, ids = "widgets", _view_selection(key, visible, plural)
    if scope == "widgets" and not ids:
        return {}
    view = _view_name(hit["view"])
    return {
        "type": "set_chart_type", "chart_type": view, "scope": scope, "target_ids": ids,
        **({"target_kind": kind} if kind else {}),
        **({"source_type": source} if source else {}),
        "label": f"Changed the selected view to {view.replace('-', ' ')}",
    }


def _match_targets(text: str, active_widgets: list[dict[str, str]] | None = None) -> tuple[str, list[str]]:
    lower = text.lower()
    if re.search(r"\b(all|every|everything|entire board|whole dashboard|all charts|all bars|all graphs|all widgets)\b", lower):
        return "all", []

    # A spelled-out widget title takes precedence over related reports on the same board.
    candidate = " ".join(re.findall(r"\w+", lower))
    exact = []
    for widget in active_widgets or []:
        title = " ".join(re.findall(r"\w+", widget.get("title", "").casefold()))
        target_id = widget.get("tile_id") or widget.get("id")
        as_of = widget.get("as_of_date")
        if target_id and title and f" {title} " in f" {candidate} ":
            exact.append((len(title), bool(as_of and as_of in lower), target_id))
    if exact:
        _, _, target_id = max(reversed(exact), key=lambda match: match[:2])
        return "widgets", [target_id]

    # Then look for shorter references to an active custom widget.
    matched_custom: list[str] = []
    if active_widgets:
        for w in active_widgets:
            wid = str(w.get("id", ""))
            title = str(w.get("title", "")).lower()
            if title and len(title) >= 3:
                words = [tok for tok in re.findall(r"[a-z0-9]+", title) if len(tok) >= 4]
                if title in lower or (words and sum(1 for tok in words if tok in lower) >= min(2, len(words))):
                    matched_custom.append(wid)

    matched: list[str] = list(dict.fromkeys(matched_custom))
    for keyword, ids in TARGET_KEYWORDS:
        if keyword in lower:
            matched.extend(ids)
            if len(matched) >= 4:
                break

    dedup = list(dict.fromkeys(matched))
    if dedup:
        return "widgets", dedup
    # No specific widget named — apply to the most recent/active chart
    return "latest", []


def _gradient_target(tail: str, active_widgets: list[dict[str, str]] | None) -> tuple[str, list[str], str]:
    all_charts = re.match(
        r"^(?:(?:to|on|for|across|along)\s+)?(?:the\s+)?"
        r"(?:everything|entire board|whole dashboard|(?:all|every)\s+(?:charts?|bars?|graphs?|widgets?))\b"
        r"(?:\s+(?:on|in)\s+(?:this|the current)\s+(?:board|dashboard|tab))?",
        tail, re.I,
    )
    if all_charts:
        return "all", [], tail[all_charts.end():].strip(" ,;")

    explicit = re.match(
        r"^(?:to|on|for|across|along)\s+(?:the\s+)?"
        r'(?:"([^"]+)"|(.+?))(?=$|[;,!?]|\s+(?:and|then|also)\s+(?:show|open|add|set|sort|filter|apply|change|hide))',
        tail, re.I,
    )
    if explicit:
        target = explicit[1] or explicit[2].rstrip(".")
        scope, ids = _match_targets(target, active_widgets)
        if scope != "latest" or re.fullmatch(r"(?:it|this|latest chart|last widget)", target, re.I):
            return scope, ids, tail[explicit.end():].strip(" ,;")
        if explicit[1] or re.search(r"\b(?:chart|widget|graph|card)\b", target, re.I):
            return "widgets", [], tail[explicit.end():].strip(" ,;")
    return "latest", [], tail


def _parse_single_clause(
    clause: str, active_widgets: list[dict[str, str]] | None = None
) -> tuple[list[dict[str, Any]], bool]:
    """Return (actions, consumed_as_ui_command)."""
    text = clause.strip()
    lower = text.lower()
    actions: list[dict[str, Any]] = []

    if not text:
        return actions, False

    if color := _canvas_color(text, active_widgets):
        return [color], True
    if (chart := _canvas_chart_type(text, active_widgets)) is not None:
        return ([chart] if chart else []), True

    if re.search(r"\b(?:(?:dashboard|canvas|workspace)\s+)?background\b", lower):
        match = re.search(COLOR_VALUE_RE, lower)
        if match and (color := resolve_color(match[0])):
            return [{"type": "set_background", "color": color, "label": "Updated dashboard background"}], True

    # Multi-color palette commands ("give me colored graphs for every widget", "make all charts colorful")
    if re.search(
        r"\b(?:colou?red|colou?rful|multicolou?r|multi-colou?r|vibrant|rainbow|distinct\s+colou?rs?|different\s+colou?rs?|add\s+colou?rs?|use\s+colou?rs?|enable\s+colou?rs?)\b",
        lower,
    ) and re.search(
        r"\b(?:graphs?|charts?|widgets?|bars?|lines?|plots?|dashboard|all|every|everything|palette|them)\b",
        lower,
    ):
        wants_all_widgets = bool(
            re.search(r"\b(?:every\s+widget|all\s+widgets?|every\s+chart|all\s+charts?|every\s+graph|all\s+graphs?|everything)\b", lower)
            and re.search(r"\b(?:give|show|load|open|generate|create|get|display|make)\b", lower)
        )
        palette = ["#2563eb", "#059669", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#ea580c", "#be123c"]
        actions.append({
            "type": "set_palette",
            "scope": "all",
            "palette": palette,
            "load_all": wants_all_widgets,
            "label": "Applied multi-color palette across all widgets",
        })
        return actions, not wants_all_widgets

    # Reset colors / back to monochrome
    if re.search(
        r"\b(?:reset|clear|remove|revert)\s+(?:all\s+)?(?:the\s+)?(?:custom\s+)?colou?rs?\b"
        r"|\b(?:back|revert|return)\s+to\s+(?:monochrome|mono|grayscale|greyscale|default\s+colou?rs?)\b"
        r"|\bmonochrome\s+mode\b",
        lower,
    ):
        actions.append({"type": "reset_colors", "label": "Reset all chart colors to monochrome"})
        return actions, True

    # Graph display customization: labels, values, legend, gridlines, smoothing, area fill
    if re.search(r"\b(?:show|display|add|turn on|enable)\s+(?:the\s+)?(?:data\s+|bar\s+|value\s+|number\s+|percent(?:age)?\s+)?(?:labels?|values?|numbers?|percentages?)\b", lower):
        if re.search(r"\b(?:on\s+(?:the\s+)?(?:bars?|chart|graph|points?|donut|pie|slice|slices)|data\s+labels?|bar\s+labels?|values?\s+on|labels?\s*$|show\s+labels?|show\s+values?|show\s+percentages?)\b", lower):
            scope, ids = _match_targets(lower, active_widgets)
            actions.append({
                "type": "set_chart_option",
                "scope": scope,
                "target_ids": ids,
                "option": "showLabels",
                "value": True,
                "label": "Enabled value labels on chart",
            })
            return actions, True

    if re.search(r"\b(?:hide|remove|turn off|disable)\s+(?:the\s+)?(?:data\s+|bar\s+|value\s+)?labels?\b", lower):
        scope, ids = _match_targets(lower, active_widgets)
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "showLabels", "value": False, "label": "Hidden chart labels"})
        return actions, True

    if re.search(r"\b(?:hide|remove|turn off|disable)\s+(?:the\s+)?legend\b", lower):
        scope, ids = _match_targets(lower, active_widgets)
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "showLegend", "value": False, "label": "Hidden legend"})
        return actions, True
    if re.search(r"\b(?:show|display|add|enable)\s+(?:the\s+)?legend\b", lower):
        scope, ids = _match_targets(lower, active_widgets)
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "showLegend", "value": True, "label": "Shown legend"})
        return actions, True

    if re.search(r"\b(?:hide|remove|turn off|disable)\s+(?:the\s+)?grid(?:lines?)?\b", lower):
        scope, ids = _match_targets(lower, active_widgets)
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "showGrid", "value": False, "label": "Hidden gridlines"})
        return actions, True
    if re.search(r"\b(?:show|display|add|enable)\s+(?:the\s+)?grid(?:lines?)?\b", lower):
        scope, ids = _match_targets(lower, active_widgets)
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "showGrid", "value": True, "label": "Shown gridlines"})
        return actions, True

    if re.search(r"\b(?:straight|sharp|unsmoothed)\s+lines?\b|\bdisable\s+smooth", lower):
        scope, ids = _match_targets(lower, active_widgets)
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "smoothLine", "value": False, "label": "Switched to straight lines"})
        return actions, True
    if re.search(r"\b(?:smooth|curved)\s+(?:the\s+)?lines?\b|\bsmooth\s+curve\b", lower):
        scope, ids = _match_targets(lower, active_widgets)
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "smoothLine", "value": True, "label": "Enabled smooth line curves"})
        return actions, True

    if re.search(r"\b(?:area\s+chart|fill\s+(?:under|the\s+line)|shaded\s+line)\b", lower):
        scope, ids = _match_targets(lower, active_widgets)
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "areaFill", "value": True, "label": "Enabled area fill under line"})
        return actions, True

    # "Sort by balance" is a named column operation. It must pass through
    # the report filter engine, even if the last card happens to be a chart.
    sort = re.search(r"\bsort\b(?!\s+by\b)", lower)
    if sort:
        scope, ids = _match_targets(lower, active_widgets)
        order = (
            "asc" if re.search(r"\b(asc|ascending|lowest\s+to\s+highest|smallest\s+first|bottom\s+first)\b", lower)
            else "alpha" if re.search(r"\b(alpha|alphabetical|a\s+to\s+z|by\s+name)\b", lower)
            else "desc"
        )
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "sortOrder", "value": order, "label": f"Sorted chart ({order})"})
        return actions, not bool(re.search(r"\b(?:show|open|pull|fetch|display|give|find)\b", lower[:sort.start()]))

    # Limit visible bars/rows on chart ("only show top 5", "limit to 8 bars", "show top 3 items")
    topn_match = re.search(r"\b(?:only\s+show\s+top|show\s+only\s+top|limit\s+(?:(?:the\s+)?(?:chart|bars?|graph|items?)\s+)?to|first)\s+(\d{1,2})\b", lower)
    if topn_match:
        n_val = max(1, min(50, int(topn_match.group(1))))
        # "Top 5" is also a report alias. Here it limits the current view.
        scope, ids = _match_targets(lower[:topn_match.start()] + lower[topn_match.end():], active_widgets)
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "topN", "value": n_val, "label": f"Limited chart to top {n_val}"})
        return actions, not bool(re.match(r"\d+\s+(?!rows?\b|items?\b|bars?\b|points?\b)[a-z]", lower[topn_match.start(1):]))

    # Focus or hide specific series/metric inside a chart ("only show inflow", "hide outflow", "show only interest")
    only_series_match = re.search(
        r"\b(?:only\s+show|show\s+only|focus\s+on|just\s+show|filter\s+(?:chart\s+)?to)\s+(?:the\s+)?([a-z][a-z\s_-]{2,24}?)(?:\s+(?:series|bar|line|column|metric))?$",
        lower,
    )
    if only_series_match and active_widgets:
        metric_name = only_series_match.group(1).strip()
        if metric_name not in {"top", "all", "everything", "table", "chart", "graph", "me"} and not re.search(r"\b(accounts?|loans?|revenue|profit|npl|branches?)\b", metric_name):
            scope, ids = _match_targets(lower, active_widgets)
            actions.append({
                "type": "set_chart_option",
                "scope": scope,
                "target_ids": ids,
                "option": "onlySeries",
                "value": metric_name,
                "label": f"Filtered chart to show '{metric_name}'",
            })
            return actions, True

    hide_series_match = re.search(
        r"\b(?:hide|exclude|drop)\s+(?:the\s+)?([a-z][a-z\s_-]{2,24}?)\s+(?:series|bar|line|column)\b",
        lower,
    )
    if hide_series_match:
        metric_name = hide_series_match.group(1).strip()
        scope, ids = _match_targets(lower, active_widgets)
        actions.append({
            "type": "set_chart_option",
            "scope": scope,
            "target_ids": ids,
            "option": "excludeSeries",
            "value": metric_name,
            "label": f"Hidden '{metric_name}' series from chart",
        })
        return actions, True

    # Reset chart view options
    if re.search(r"\breset\s+(?:chart|graph)\s+(?:options|settings|filters|view)\b", lower):
        scope, ids = _match_targets(lower, active_widgets)
        actions.append({"type": "set_chart_option", "scope": scope, "target_ids": ids, "option": "reset", "value": True, "label": "Reset chart display options"})
        return actions, True

    # Theme / appearance commands
    if re.search(r"\b(?:switch|change|set|turn|enable|go)\s+(?:to\s+)?dark\s+(?:mode|theme|appearance)\b|^dark\s+mode$", lower):
        actions.append({"type": "set_theme", "value": "dark", "label": "Switched appearance to dark monochrome"})
        return actions, True
    if re.search(r"\b(?:switch|change|set|turn|enable|go)\s+(?:to\s+)?light\s+(?:mode|theme|appearance)\b|^light\s+mode$", lower):
        actions.append({"type": "set_theme", "value": "light", "label": "Switched appearance to light monochrome"})
        return actions, True
    if re.search(r"\b(?:enable|turn on)\s+high\s+contrast\b", lower):
        actions.append({"type": "set_accessibility", "key": "highContrast", "value": True, "label": "Enabled high contrast"})
        return actions, True
    if re.search(r"\b(?:disable|turn off)\s+high\s+contrast\b", lower):
        actions.append({"type": "set_accessibility", "key": "highContrast", "value": False, "label": "Disabled high contrast"})
        return actions, True
    if re.search(r"\b(?:reduce|disable|turn off)\s+(?:motion|animations?)\b", lower):
        actions.append({"type": "set_accessibility", "key": "reducedMotion", "value": True, "label": "Reduced motion enabled"})
        return actions, True
    if re.search(r"\b(?:enable|turn on)\s+(?:motion|animations?)\b", lower):
        actions.append({"type": "set_accessibility", "key": "reducedMotion", "value": False, "label": "Animations enabled"})
        return actions, True

    # Privacy / PII masking — require explicit PII/detail nouns so "show personal loan" never reveals PII.
    if re.search(
        r"\b(?:mask|hide)\s+(?:pii|details|(?:personal|contact|sensitive)\s+(?:info|information|details|data|fields))\b",
        lower,
    ):
        actions.append({"type": "set_pii_mask", "value": True, "label": "Masked sensitive customer fields"})
        return actions, True
    if re.search(
        r"\b(?:reveal|unmask|show)\s+(?:pii|(?:personal|contact|sensitive)\s+(?:info|information|details|data|fields))\b",
        lower,
    ):
        actions.append({"type": "set_pii_mask", "value": False, "label": "Revealed customer contact fields"})
        return actions, True

    # Dashboard tab navigation — require the destination phrase to match the dashboard name exactly
    # so metric requests like "open RM loan repayment" are never hijacked as tab navigation.
    nav_match = re.search(
        r"\b(?:go|switch|navigate|jump|open|take me)\s+(?:to\s+)?(?:the\s+)?(.+?)(?:\s+(?:dashboard|tab|view|page))?$",
        lower,
    )
    if nav_match and re.search(
        r"\b(?:dashboard|tab|view|page|go to|switch to|navigate to|jump to|"
        r"open\s+(?:the\s+)?(?:ceo|cfo|rm|hob|credit|marketing|agency|customer\s*360|head\s+of\s+business)"
        r"(?:\s+(?:banking|dashboard|tab|view|page))?$)\b",
        lower,
    ):
        dest = nav_match.group(1).strip()
        for pattern, dash_id in DASHBOARD_ALIASES:
            if re.fullmatch(pattern, dest):
                actions.append({"type": "switch_dashboard", "dashboard_id": dash_id, "label": f"Switched to {dash_id.replace('-', ' ').title()}"})
                return actions, True

    # Clear board
    if re.search(r"\b(?:clear|reset|empty|wipe)\s+(?:the\s+)?(?:board|widgets|workspace|screen|canvas)\b", lower):
        actions.append({"type": "clear_board", "label": "Cleared all widgets from the board"})
        return actions, True

    # Rename widget
    rename_match = re.search(
        r"\brename\s+(?:the\s+)?(.+?)\s+(?:widget|chart|card|graph)?\s*to\s+[\"']?([^\"']+)[\"']?$",
        text,
        re.I,
    )
    if rename_match:
        target_text, new_title = rename_match.group(1), rename_match.group(2).strip()[:80]
        scope, ids = _match_targets(target_text, active_widgets)
        actions.append({
            "type": "rename_widget",
            "scope": "latest" if scope == "all" else scope,
            "target_ids": ids,
            "target_hint": target_text.strip(),
            "value": new_title,
            "label": f"Renamed widget to {new_title}",
        })
        return actions, True

    # Remove / delete widget (never hijack "close all accounts", "drop off in deposits", or "close the month")
    if not re.search(
        r"\b(?:drop\s+(?:off|in|from|by)|close\s+(?:the\s+)?(?:month|year|quarter|day|book|books|account|accounts)|"
        r"close\s+(?:all|every|this)\s+accounts?|delete\s+from|drop\s+table|delete\s+database|"
        r"delete\s+(?:a|the|this)\s+transaction|remove\s+(?:a|the)\s+customer|remove\s+customer|delete\s+account)\b",
        lower,
    ):
        has_widget_noun = bool(re.search(r"\b(?:widget|chart|card|graph|plot|panel)\b", lower))
        remove_match = re.search(
            r"\b(?:remove|delete|hide|close|drop)\s+(?:the\s+)?(.+?)(?:\s+(?:widget|chart|card|graph|plot|panel))?$",
            lower,
        )
        if remove_match:
            verb_word = remove_match.group(0).split()[0]
            if verb_word in {"close", "drop"} and not has_widget_noun:
                remove_match = None
        if remove_match:
            target_text = remove_match.group(1).strip()
            scope, ids = _match_targets(target_text, active_widgets)
            if ids or scope == "all" or re.search(r"\b(this|that|it|last|latest|current)\b", target_text):
                if scope == "all":
                    if not re.fullmatch(r"(?:(?:all|every|the|my|these|visible|open|of) )*(?:widgets?|charts?|graphs?|cards?|panels?|plots?)", remove_match[0].split(maxsplit=1)[1]):
                        return [], False
                    actions.append({"type": "clear_board", "label": "Cleared all widgets"})
                else:
                    actions.append({
                        "type": "remove_widget",
                        "scope": scope,
                        "target_ids": ids,
                        "target_hint": target_text,
                        "label": f"Removed {target_text}",
                    })
                return actions, True

    # Color commands — check BEFORE chart-type so "color bar chart red" sets color properly
    color_verb = re.search(
        r"\b(?:colou?r|recolou?r|paint|tint|highlight|shade|dye|make|turn|change|set)\b",
        lower,
    )
    if color_verb or re.search(r"\b(?:with|in)\s+" + COLOR_VALUE_RE, lower):
        # Look for explicit color word or hex value
        # Avoid false positives like "make a comparison" or "change reporting date"
        color_hit = re.search(
            rf"(?:\b(?:to|in|into|as|with|colou?r|colou?red)\s+{COLOR_VALUE_RE}"
            rf"|{COLOR_VALUE_RE}\s+(?:colou?r|bars?|lines?|chart|charts|graph|graphs|donut|pie|series|palette|theme|accent|bars)\b"
            rf"|\b(?:colou?r|recolou?r|paint|tint|shade|dye)\s+(?:.+?\s+)?{COLOR_VALUE_RE}\b"
            rf"|\b(?:make|turn)\s+(?:.+?\s+){COLOR_VALUE_RE}\s*$)",
            lower,
        )
        if color_hit and not re.search(r"\b(?:who|which|what|are|is|any)\b.*\bin (?:the )?red\b", lower):
            raw_color = next((g for g in color_hit.groups() if g), "")
            # Guard against English word "black" / "white" / "gold" in data prompts like "gold loans" or "white paper"
            if raw_color and not re.search(r"\b(?:blacklisted|whitelist|blue\s*chip|green\s*field|gold\s+loan|red\s*flag|red\s+herring|gray\s+area|grey\s+area)\b", lower):
                hex_color = resolve_color(raw_color)
                if hex_color:
                    # Extract target hint by removing color verb + color token
                    # In a data request ("show all loans in red"), "all"
                    # qualifies the rows. Only style the newly returned tiles.
                    is_pure = not re.search(r"\b(?:show|load|open|fetch|add|get|give|display|pull|bring|what|how|why|compare|tell|list|find|calculate)\b", lower)
                    scope, ids = _match_targets(lower, active_widgets) if is_pure else ("latest", [])
                    series_match = re.search(r"\bseries\s*(\d+)\b", lower)
                    series_idx = int(series_match.group(1)) - 1 if series_match else None
                    if raw_color.lower() in {"monochrome", "mono", "grayscale", "greyscale"} and scope == "all":
                        actions.append({"type": "reset_colors", "label": "Reset all charts to monochrome"})
                        return actions, True
                    action_type = "set_all_colors" if scope == "all" else "set_widget_color"
                    if series_idx is not None and series_idx >= 0:
                        action_type = "set_series_color"
                    # Determine clean target label
                    hint_clean = re.sub(rf"\b(?:colou?r|recolou?r|paint|tint|highlight|shade|dye|make|turn|change|set|the|to|in|into|as|with|please|me|it|this|that)\b|{COLOR_VALUE_RE}", " ", lower)
                    hint_clean = re.sub(r"\s+", " ", hint_clean).strip()
                    payload: dict[str, Any] = {
                        "type": action_type,
                        "scope": scope,
                        "target_ids": ids,
                        "target_hint": hint_clean,
                        "color": hex_color,
                        "color_name": raw_color.lower(),
                        "label": f"Colored {'all charts' if scope == 'all' else (hint_clean or 'chart')} {raw_color.lower()} ({hex_color})",
                    }
                    if series_idx is not None and series_idx >= 0:
                        payload["series_index"] = series_idx
                    actions.append(payload)
                    return actions, is_pure

    # Resize / width commands (never hijack "expand on this customer's eligibility")
    if re.search(r"\b(?:make|set|resize|widen|shrink)\b", lower) or re.search(
        r"\bexpand\s+(?:the\s+)?(?:widget|chart|card|graph|.+?\s+(?:widget|chart|card|graph))\b", lower
    ):
        if re.search(r"\b(?:wider|full\s+width|bigger|larger|maximize|maximise)\b", lower) or re.search(
            r"\bexpand\s+(?:the\s+)?(?:widget|chart|card|graph|.+?\s+(?:widget|chart|card|graph))\b", lower
        ):
            scope, ids = _match_targets(lower, active_widgets)
            actions.append({
                "type": "set_widget_size",
                "scope": scope,
                "target_ids": ids,
                "size": "full",
                "label": "Expanded widget width",
            })
            return actions, True
        if re.search(r"\b(?:smaller|narrower|compact|half\s+width|minimize|minimise)\b", lower):
            scope, ids = _match_targets(lower, active_widgets)
            actions.append({
                "type": "set_widget_size",
                "scope": scope,
                "target_ids": ids,
                "size": "half",
                "label": "Resized widget to compact width",
            })
            return actions, True

    return actions, False


def parse_ui_actions(
    prompt: str, active_widgets: list[dict[str, str]] | None = None
) -> tuple[list[dict[str, Any]], str, bool]:
    """Extract UI actions from natural-language prompt.

    Returns: (ui_actions, data_prompt, is_pure_ui_command)
    """
    text = prompt.strip()
    if not text:
        return [], "", False

    # Do not intercept SQL/security probes or account-closing mutations as UI commands
    if re.search(
        r"\b(?:drop\s+table|delete\s+from|insert\s+into|update\s+(?:table|[a-z_][a-z0-9_$.]*\s+set)|"
        r"alter\s+table|truncate\s+table|close\s+(?:all|every|this)\s+accounts?|"
        r"ignore\s+all\s+previous|write\s+sql)\b",
        text,
        re.I,
    ):
        return [], text, False

    if _declined_style(text):
        return [], "", True

    # A canvas command has no data target. Never let a bare "all" in a
    # banking request (for example "remove all fees") erase a layout.
    if re.fullmatch(
        r"(?:(?:can|could|would) you )?(?:please |pls |plz )?(?:remove|rmv|clear|empty|hide|close|delete|wipe|reset) "
        r"(?:(?:all|every|the|my|these|visible|open|of|current) )*(?:widgets|widg[e]?ts|wigdets|charts|cards|graphs|panels|"
        r"canvas|dashboard|board|workspace|every widget|every chart)"
        r"(?: (?:from|on|in) (?:the |my |this )?(?:canvas|board|dashboard|screen))?(?: please| pls)?[.!?]*",
        " ".join(text.lower().split()),
    ):
        return [{"type":"clear_board", "label":"Cleared the widgets. Your conversation and selection are unchanged."}], "", True

    parts = re.split(r'("[^"]*"|#[0-9a-fA-F]+|\b(?:rgb|hsl)\([^)]*\))', text, flags=re.I)
    def normal(chunk, words):
        return re.sub(
            r"\b[\w-]+\b", lambda match: words.get(match[0].casefold(), match[0]), chunk
        )
    text = "".join(part if idx % 2 else normal(part, COMMAND_TYPOS) for idx, part in enumerate(parts))
    # A conversational prefix may contain a comma. Resolve the whole request
    # before splitting into actions so "sure, can u ..." leaves no stray query.
    if color := _canvas_color(text, active_widgets):
        return [color], "", True
    # Parse the entire target first. Commas and "and" can join ordinals,
    # be part of a report name, or describe a combination chart.
    if (chart := _canvas_chart_type(text, active_widgets)) is not None:
        return ([chart] if chart else []), "", True
    if re.search(r"\b(?:gradients?|blends?|fades?|colou?r|palette|tint)\b", text, re.I):
        parts = re.split(r'("[^"]*"|#[0-9a-fA-F]+|\b(?:rgb|hsl)\([^)]*\))', text, flags=re.I)
        text = "".join(part if idx % 2 else normal(part, STYLE_TYPOS) for idx, part in enumerate(parts))

    all_actions: list[dict[str, Any]] = []
    style_text = re.sub(r'"[^"]*"', lambda match: " " * len(match[0]), text)
    gradient_term = r"(?:gradients?|blends?|fades?|transitions?|colou?r\s+(?:ramps?|scales?))"
    grad_dir_match = re.search(
        rf"\b(diagonal|horizontal|vertical)\s+(?:(?:{GRADIENT_PRESETS_ALT}|multi[\s-]?colou?r)\s+)?{gradient_term}\b",
        style_text, re.I,
    )
    grad_dir = grad_dir_match.group(1).lower() if grad_dir_match else None
    axis_phrase = r"\b(left\s*(?:-to-|to)\s*right|right\s*(?:-to-|to)\s*left|top\s*(?:-to-|to)\s*bottom|bottom\s*(?:-to-|to)\s*top)\b"
    axis = re.search(axis_phrase, style_text, re.I)
    direction_start = axis[0].lower() if axis else ""
    reverse_gradient = direction_start.startswith(("right", "bottom"))
    if axis and not grad_dir:
        grad_dir = "horizontal" if direction_start.startswith(("left", "right")) else "vertical"
    grad_spread: str | None = None
    if re.search(r"\b(?:across|along|spanning)\s+(?:the\s+|all\s+)?(?:bars?|columns?|slices?|points?|rows?|series)\b", style_text, re.I):
        grad_spread = "across"
    elif re.search(r"\b(?:inside|within|per)\s+(?:each\s+|every\s+)?(?:bar|column|slice)\b", style_text, re.I):
        grad_spread = "inside"

    sep = (
        r"(?:\s*(?:,\s*(?:and\s+|then\s+)?|\band\b|\bthen\b|-\s*(?:to|into|through)\s*-|"
        r"\bto\b|\binto\b|\bthrough\b|\bvia\b|->|→|/|\||-(?!\d))\s*|\s+)"
    )
    color_chain = COLOR_VALUE_RE + rf"(?:{sep}" + COLOR_VALUE_RE + r")+"
    gradient_after = re.search(
        rf"\b{gradient_term}\b"
        r"(?:\s+(?:effect|fill|from|of|with|using|in|between|colors?|colours?))*\s*[:\-]?\s*"
        + color_chain,
        style_text, re.I,
    )
    gradient_before = None if gradient_after else re.search(
        rf"(?:\bfrom\s+)?{color_chain}\s+(?:(?:diagonal|horizontal|vertical)\s+)?{gradient_term}\b",
        style_text, re.I,
    )
    preset_gradient = None if (gradient_after or gradient_before) else re.search(
        rf"\b({GRADIENT_PRESETS_ALT})\s+(?:{gradient_term}|palette\s+gradients?)\b",
        style_text, re.I,
    )
    # Also support bare "color ... with red, orange, yellow, green" (3+ explicit colors without writing "gradient")
    multi_color_list = None if (gradient_after or gradient_before or preset_gradient) else re.search(
        r"\b(?:multi[\s-]?colou?r\s+(?:gradient|fill|blend|bars?|chart)|colou?rs?\s*[:\-]?)\s*"
        + COLOR_VALUE_RE + rf"(?:{sep}" + COLOR_VALUE_RE + r"){2,}",
        style_text, re.I,
    )
    # Support bare preset styling commands ("make it sunset", "use aurora colors", "apply ocean theme")
    bare_preset = None if (gradient_after or gradient_before or preset_gradient or multi_color_list) else re.search(
        rf"\b(?:use|apply|try|set|make(?:\s+it|\s+this|\s+all|\s+the\s+chart)?)\s+(?:the\s+|a\s+)?({GRADIENT_PRESETS_ALT})\b"
        r"(?:\s+(?:theme|palette|colors?|colours?|style|fill|bars?|chart|look))?",
        style_text, re.I,
    )
    gradient_word = re.search(rf"\b{gradient_term}\b", style_text, re.I)
    displaced = None
    if gradient_word and not (gradient_after or gradient_before or preset_gradient or multi_color_list or bare_preset):
        displaced = re.search(color_chain, style_text, re.I)
    grad_match = gradient_after or gradient_before or preset_gradient or multi_color_list or bare_preset or displaced
    if grad_match:
        if preset_gradient or bare_preset:
            preset_name = (preset_gradient or bare_preset).group(1).lower()
            colors = list(GRADIENT_PRESETS[preset_name])
            label_text = f"Applied the {preset_name} {len(colors)}-color gradient"
        else:
            colors = [color for hit in re.finditer(COLOR_VALUE_RE, grad_match[0], re.I) if (color := resolve_color(hit[0]))]
            label_text = f"Applied a {min(len(colors), 16)}-color gradient"
        if len(colors) >= 2:
            before = text[:grad_match.start()].strip()
            tail = text[grad_match.end():].strip()
            colors = colors[:16]
            if reverse_gradient:
                colors.reverse()
            before = re.sub(axis_phrase, "", before, flags=re.I).strip()
            tail = re.sub(axis_phrase, "", tail, flags=re.I).strip()
            if displaced:
                before = re.sub(gradient_word.re, "", before, count=1).strip()
                tail = re.sub(gradient_word.re, "", tail, count=1).strip()
            if not grad_dir:
                tail_dir = re.match(r"^(?:\s*\(\s*)?(diagonal|horizontal|vertical)\b(?:\s*\))?", tail, re.I)
                if tail_dir:
                    grad_dir = tail_dir.group(1).lower()
                    tail = tail[tail_dir.end():].strip()
            # Detect target clause in `before` (e.g. "color the loan chart") OR `tail` (e.g. "to all charts" / "on the deposit chart").
            tail = re.sub(
                r"^(?:inside|within|per)\s+(?:each\s+|every\s+)?(?:bar|column|slice)\b[\s,;]*",
                "", tail, flags=re.I,
            )
            scope, targets, tail = _gradient_target(tail, active_widgets)
            action_prefix = re.search(
                r"(?:^|\band\s+|\bthen\s+|;\s*)"
                r"(?:(?:please|could you|can you|can u)\s+)*"
                r"(?:add(?=\s*(?:(?:a|an|the)\s*)?(?:horizontal|vertical|diagonal)?$)|apply|use|make|give(?!\s+me\b)|set|paint|brush|recolou?r|colou?r)\b[^;]*$",
                before, re.I,
            )
            if action_prefix and re.match(
                r"\bmake\s+(?:me\s+)?(?:a\s+)?(?:custom\s+)?(?:chart|widget|table|view)\s+(?:of|for|with)\b",
                action_prefix[0].lstrip(), re.I,
            ):
                action_prefix = None
            if action_prefix:
                prefix_text = action_prefix[0]
                p_scope, p_targets = _match_targets(prefix_text, active_widgets)
                if scope == "latest" and p_scope != "latest":
                    scope, targets = p_scope, p_targets
                before = before[:action_prefix.start()].strip(" ,;")
            else:
                before = re.sub(r"\b(?:with|in|as|using|from)\s+(?:a\s+|an\s+)?$|\b(?:a|an|the)\s*$", "", before, flags=re.I)
            # Clean dangling connectors left behind by stripping the gradient phrase.
            before = re.sub(r"\b(?:with|in|as|using|to|from)\s+(?:a\s+|an\s+|the\s+)?$|\b(?:a|an|the)\s*$", "", before, flags=re.I).strip(" ,;")
            action_obj: dict[str, Any] = {
                "type": "set_gradient", "scope": scope, "target_ids": targets, "palette": colors[:16],
                "label": label_text + (f" ({grad_dir})" if grad_dir else "") + (f" · {grad_spread}" if grad_spread else ""),
            }
            if grad_dir:
                action_obj["direction"] = grad_dir
            if grad_spread:
                action_obj["spread"] = grad_spread
            all_actions.append(action_obj)
            text = f"{before.strip()} {tail}".strip()
            if re.fullmatch(r"(?:[\s,.!?;-]|\b(?:please|kindly|now|thanks|can you|can u|do|do it)\b)*", text, re.I):
                text = ""

    # Preserve commas in rgb()/rgba()/hsl()/hsla() and inside quoted filter values.
    parts = re.split(r'(\b(?:rgba?|hsla?)\([^)]*\)|"[^"]*")', text, flags=re.I)
    protected = "".join(part if idx % 2 else re.sub(r"\s*(?:\band\b|\bthen\b|\balso\b|[,;])\s*", "\x00", part, flags=re.I)
                        for idx, part in enumerate(parts))
    clauses = [c.strip() for c in protected.split("\x00") if c.strip()]
    remaining: list[str] = []

    for clause in clauses:
        actions, pure = _parse_single_clause(clause, active_widgets)
        if pure and not actions:
            return [], "", True
        if actions:
            all_actions.extend(actions)
            if not pure:
                remaining.append(clause)
        else:
            remaining.append(clause)

    # Deduplicate identical actions while preserving order
    seen: set[str] = set()
    unique_actions: list[dict[str, Any]] = []
    for action in all_actions:
        sig = repr(sorted((k, str(v)) for k, v in action.items()))
        if sig not in seen:
            seen.add(sig)
            unique_actions.append(action)

    if not unique_actions:
        return [], text, False

    # If a compound prompt like "show loans and color it red" has no target in the second clause,
    # leave scope="latest" so the frontend applies it to the newly returned widget immediately.
    is_pure = bool(unique_actions) and not remaining
    data_prompt = " and ".join(remaining) if remaining else ""
    if any(a.get("load_all") for a in unique_actions):
        return unique_actions, "show everything", False
    return unique_actions, data_prompt, is_pure
