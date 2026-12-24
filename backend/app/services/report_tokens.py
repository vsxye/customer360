"""Split fused words conservatively for report selection, never for executing a filter."""

# These stems are unambiguous *inside a report phrase*. Site, currency,
# account and identifier values are deliberately outside this dictionary.
PARTS = frozenset("""
show shw me get fetch give list tell what is the my please pls plz need check
can you want pull display plot chart graph table by to of in and per for wise
top bottom best worst total net large highest lowest month monthly year yearly
current last this end daily growth trend available outstanding overdue balance balances
account accounts acct accts acc bal bals deposit deposits dep deps amount amt
customer customers cust cif client portfolio branch branches brnch brnchs segment segments seg
channel channels currency ccy type mix product products manager relationship rm rms hni
loan loans ln lns paid payment payments pmt pmts repayment repayments repaymnt repaymnts repymnts credit emi
principal lending limit utilisation utilization arrears delinquency ratio ratios npl
cost cst income incm incme expense expenses profit loss pnl mtd yoy fees commission commissions
cash flow inflow inflows outflow outflows revenue performance status dormant active
transaction transactions txn txns risk assessment rsk assmt exposure exposures
""".split())
ANCHORS = frozenset("""
balance balances account accounts acct accts acc bal bals deposit deposits dep deps
customer customers cust client portfolio branch branches brnch brnchs segment segments seg
channel channels currency ccy product products manager rm rms hni loan loans ln lns
payment payments pmt pmts repayment repayments credit principal lending utilisation
utilization arrears delinquency ratio ratios npl cost income profit loss pnl fees commission
cash flow inflow inflows outflow outflows revenue performance dormant transaction transactions
txn txns risk assessment exposure exposures
""".split())
MAX_PART = max(map(len, PARTS))


def split_joined(word: str) -> str | None:
    """Minimum-cut segmentation. Tied paths, non-words and long inputs stay literal."""
    if not 6 <= len(word) <= 48 or not word.isascii() or not word.isalpha() or word in PARTS:
        return None
    # Keep one representative path and its ambiguity flag for each suffix.
    paths = {len(word): ((), False)}
    for start in range(len(word) - 2, -1, -1):
        for end in range(start + 2, min(len(word), start + MAX_PART) + 1):
            if end not in paths or word[start:end] not in PARTS:
                continue
            tail, tied = paths[end]
            if len(tail) >= 6:
                continue
            proposal = (word[start:end], *tail)
            prior = paths.get(start)
            if not prior or len(proposal) < len(prior[0]):
                paths[start] = (proposal, tied)
            elif len(proposal) == len(prior[0]):
                paths[start] = (prior[0], True)
    best, tied = paths.get(0, ((), False))
    if tied or len(best) < 2 or ANCHORS.isdisjoint(best):
        return None
    return " ".join(best)
