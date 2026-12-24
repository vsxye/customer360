import pytest

from app.agents.review import review_reports
from app.services.context_resolver import ContextError

DAY = "2025-12-31"
REPORT = "c360-accounts"


def check(**changes):
    report = {
        "source": "demo-reporting",
        "as_of_date": DAY,
        "demo": True,
        "snapshot_id": "a",
        "scope": "customer",
        "rows": [{"balance": 42}],
    }
    return review_reports(
        [REPORT],
        {REPORT: {**report, **changes}},
        DAY,
        demo=True,
        customer=True,
        account=False,
        manager=False,
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"source": "oracle-thin"},
        {"source": "unsupported"},
        {"scope": "account"},
        {"as_of_date": "2025-11-30"},
        {"scope": "bank"},
        {"demo": False},
        {"snapshot_id": None},
    ],
)
def test_reject_inconsistent_reports(changes):
    with pytest.raises(ContextError, match="No results were released"):
        check(**changes)


def test_flag_empty_and_truncated_sources_without_suppressing_table():
    assert [s.status for s in check()] == ["ok", "ok"]
    assert check(rows=[])[1].status == "fallback"
    assert check(possibly_truncated=True)[1].status == "fallback"
    assert "42" not in str(check())


def test_reject_mixed_snapshots_and_extra_reports():
    reports = {
        key: dict(
            source="postgres-snapshot",
            as_of_date=DAY,
            snapshot_id=key,
            scope="customer",
            rows=[{"balance": 1}],
        )
        for key in [REPORT, "c360-net-position"]
    }
    for keys in [[REPORT], list(reports)]:
        with pytest.raises(ContextError):
            review_reports(
                keys, reports, DAY, demo=False, customer=True, account=False, manager=False
            )
