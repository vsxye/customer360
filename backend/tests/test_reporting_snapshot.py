from datetime import datetime

import pytest

from app.db.import_reporting import pg_type, required_objects
from app.db.verify_reporting import canonical
from app.services.query_registry import APPROVED_QUERY_REGISTRY
from app.services.reporting_store import postgres_sql


def test_every_approved_query_translates_and_keeps_bind_parameters():
    for spec in APPROVED_QUERY_REGISTRY.values():
        query = postgres_sql(spec.sql)
        assert 'oracle_reporting.' in query
        assert 'DATE_TRUNC(\'MM\'' not in query
        assert 'DATE_TRUNC(\'DD\'' not in query
        for parameter in spec.required_params:
            assert '%(' + parameter + ')s' in query


def test_translation_preserves_oracle_date_and_division_semantics():
    query = postgres_sql("SELECT TRUNC(exec_date,'MM'),TRUNC(exec_date),LAST_DAY(exec_date),a/b,TRIM(rm) FROM source")
    assert "DATE_TRUNC('MONTH'" in query and "DATE_TRUNC('DAY'" in query
    assert 'CAST(a AS DECIMAL)' in query or 'CAST(a AS NUMERIC)' in query
    assert "NULLIF(TRIM(rm), '')" in query
    assert 'oracle_reporting.source' in query


def test_import_plan_covers_all_reports_and_profile_lookups():
    tables, columns = required_objects()
    assert len(tables) == 24
    assert {'DTMAS_CIF_DETAILS_FCUBS_NBS', 'TVMAS_CL_DETAILS', 'FTMAS_ATN_BALANCE_FCUBS', 'NIM_REPORT'} <= set(tables)
    assert {'RISK_RATING', 'SALARY', 'ACCOUNT_NO', 'PAID_DATE'} <= columns
    assert 'RM_MAP' not in tables


def test_oracle_money_and_dates_are_preserved_and_unknown_types_fail():
    assert pg_type({'data_type': 'NUMBER', 'data_precision': 22, 'data_scale': 4}) == 'numeric'
    assert pg_type({'data_type': 'DATE', 'data_precision': None, 'data_scale': None}) == 'timestamp'
    with pytest.raises(ValueError):
        pg_type({'data_type': 'UNKNOWN', 'data_precision': None, 'data_scale': None})
    assert canonical([{'date': datetime(2025, 12, 31), 'value': 1.2}]) == canonical([{'value': 1.2, 'date': '2025-12-31'}])
    assert canonical([{'count': 2}]) == canonical([{'count': 2.0}])


def test_percentage_literals_are_escaped_for_psycopg():
    query = postgres_sql("SELECT '%' AS unit FROM t WHERE exec_date=:exec_date")
    assert "'%%'" in query
    assert '%(exec_date)s' in query


def test_readiness_requires_a_published_snapshot(monkeypatch):
    from app.config import settings
    from app.services import reporting_store
    monkeypatch.setattr(settings, 'reporting_backend', 'postgres')
    monkeypatch.setattr(reporting_store, 'snapshot_info', lambda: (_ for _ in ()).throw(RuntimeError()))
    assert reporting_store.reporting_status()['available'] is False


def test_snapshot_context_keeps_a_request_on_one_immutable_generation(monkeypatch):
    from app.services import reporting_store
    info = {'run_id': 'old', 'data_schema': 'reporting_data_old'}
    monkeypatch.setattr(reporting_store, 'get_engine', lambda: pytest.fail('Pinned reads must not resolve the new snapshot'))
    with reporting_store.using_snapshot(info):
        assert reporting_store.snapshot_info() is info
        assert 'reporting_data_old.' in postgres_sql('SELECT * FROM t', reporting_store.snapshot_info()['data_schema'])
    assert reporting_store.CURRENT_SNAPSHOT.get() is None


def test_legacy_router_import_uses_the_maintained_graph():
    from app.agents import assistant_graph as maintained
    from app.services import assistant_graph as legacy
    assert legacy is maintained
