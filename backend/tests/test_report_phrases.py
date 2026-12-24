"""Desk-specific routing, request integrity and generated-file provenance."""

import gzip
import hashlib
import json
from pathlib import Path

import pytest

from app.services.report_phrases import match_report_phrase, preview_phrases
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

TRAINING = Path(__file__).resolve().parents[1] / "training"


@pytest.mark.parametrize(
    ("desk", "question", "report"),
    [
        ("ceo", " Can U show me   costs relative to income per branch PLZ??", "ceo-cost-income"),
        ("ceo", "shw me top five branches by fees in table format", "ceo-top-branches"),
        ("ceo", "gimme lowest ranked branches by fee income", "ceo-bottom-branches"),
        ("ceo", "lowest fee branches", "ceo-bottom-branches"),
        ("ceo", "let's check YoY P&L", "ceo-yoy-pnl"),
        ("ceo", "npl by seg", "ceo-npl-segment"),
        ("credit", "branch wise npls", "crd-npl-branch"),
        ("credit", "ＰＬＳ show unpaid loan dues by brnch", "crd-arrears-branch"),
        ("credit", "shw me loans booked at each branch", "crd-loans-branch"),
        ("credit", "biggest corporate borrowers", "ceo-large-exposure"),
        ("cfo", "could you bring up P&L", None),
        ("cfo", "daily earnings movement for review", "cfo-mtd-pnl"),
        ("cfo", "NIM", "cfo-gl-summary"),
        ("customer-360", "get this customer's deposit accounts", "c360-accounts"),
        ("customer-360", "dpd", "c360-delinquency"),
        ("customer-360", "dpd history", "c360-credit-history"),
        ("customer-360", "plz pull unpaid loan principal for this client", "c360-loan-position"),
        ("rm", "need loan pmts for this rm", "rm-loan-repayment"),
        ("rm", "can u get me rm deposit leader by branch", "rm-best-by-branch"),
        (
            "head-of-business",
            "annual deposit trend for high net worth clients",
            "hob-deposit-trend",
        ),
        ("marketing", "pull up accounts marked dormant by branch", "mkt-dormant-by-branch"),
        ("marketing", "open dormant account listing", "mkt-dormant-accounts"),
        ("agency-banking", "deposit inflows by ccy", "agb-inflow-by-account-currency"),
        ("agency-banking", "deposits by branch", "agb-branch-deposits"),
        ("agency-banking", "leading branches by deposit inflows", "agb-top-inflow"),
    ],
)
def test_requests(desk, question, report):
    assert match_report_phrase(desk, question) == report


@pytest.mark.parametrize(
    ("desk", "question"),
    [
        ("customer-360", "show customer profile for CIF 123456"),
        ("customer-360", "hide customer profile"),
        ("customer-360", "show kyc status for another client"),
        ("customer-360", "unmask customer profile"),
        ("customer-360", "acct balances for this customer and risk rating"),
        ("rm", "rm deposit trend for James"),
        ("credit", "loans financed by branch after September"),
        ("credit", "npl by segment"),
        ("ceo", "npl by branch"),
        ("ceo", "what about 2025-03-12 cost to income"),
        ("ceo", "do not show me cir"),
        ("ceo", "show cir if over 10%"),
        ("ceo", "show me cir in red"),
        ("ceo", "show all widgets in red"),
        ("ceo", "cir " + "?" * 250),
        ("unknown", "show npl by segment"),
        ("", ""),
    ],
)
def test_no_partial_matches_or_scope_changes(desk, question):
    assert match_report_phrase(desk, question) is None


def test_grammar_and_preview_cover_exactly_the_registered_reports():
    grammar = preview_phrases()
    assert set(grammar["cores"]) == set(DASHBOARD_ALL_WIDGETS)
    for terms in [grammar["prefixes"], grammar["suffixes"]]:
        assert len(terms) == len(set(terms))
        assert "" in terms
    for desk, labels in DASHBOARD_ALL_WIDGETS.items():
        entries = grammar["cores"][desk]
        assert set(entries.values()) == set(labels)
        for core, label in entries.items():
            assert match_report_phrase(desk, core) == label
            assert match_report_phrase(desk, "can u show me " + core + " as a table") == label
    grammar["cores"]["ceo"]["fake report"] = "fake"
    assert match_report_phrase("ceo", "fake report") is None


def test_generated_snapshot_is_current_balanced_and_intact():
    grammar = preview_phrases()
    manifest = json.loads((TRAINING / "report-phrases.stats.json").read_text())
    payload = json.dumps(grammar, sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(payload).hexdigest() == manifest["grammar_sha256"]
    assert manifest["counts"] == dict.fromkeys(DASHBOARD_ALL_WIDGETS, 105_000)
    for desk, labels in DASHBOARD_ALL_WIDGETS.items():
        assert manifest["cores"][desk] == len(grammar["cores"][desk])
        assert manifest["reports"][desk] == dict.fromkeys(labels, 105_000 // len(labels))
    digest = hashlib.sha256()
    total = 0
    with gzip.open(TRAINING / "report-phrases.jsonl.gz", "rb") as compressed:
        while block := compressed.read(1 << 20):
            digest.update(block)
            total += block.count(b"\n")
    assert total == sum(manifest["counts"].values()) == manifest["total"]
    assert digest.hexdigest() == manifest["sha256"]
