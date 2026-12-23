import sqlite3

import pytest

from app.services.dashboard_queries import DASHBOARD_METRICS
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, keyword_route


@pytest.mark.parametrize('prompt', [
    'Branchwise give me the best performing RM',
    'Give me the best relationship manager per branch',
    'Who is the highest performing RM in each branch?',
    'Show top performing relationship managers by branch',
])
def test_branch_rm_question_uses_specific_report_from_every_tab(prompt):
    for dashboard in DASHBOARD_ALL_WIDGETS:
        assert keyword_route(prompt, dashboard) == ['rm-best-by-branch']


def test_branch_ranking_query_handles_ties_and_excludes_invalid_assignments():
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    db.executescript('''
        CREATE TABLE dtmas_cif_details_fcubs(cust_no TEXT, relationship_mngr TEXT);
        CREATE TABLE tvmas_cas_count_det(cif_no TEXT, acc_branch_code TEXT, lcy_bal REAL, exec_date TEXT, ac_type TEXT);
        CREATE TABLE dtmas_brn_details_fcubs(branch_code TEXT, branch_name TEXT);
        INSERT INTO dtmas_brn_details_fcubs VALUES ('001', 'Branch A'), ('002', 'Branch B');
        INSERT INTO dtmas_cif_details_fcubs VALUES ('1','RM A'), ('1','RM A'), ('2','RM B'), ('3','RM C'),
            ('4','Retail'), ('5','Ambiguous A'), ('5','Ambiguous B'), ('6',NULL), ('7','RM D');
        INSERT INTO tvmas_cas_count_det VALUES
            ('1','001',100,'2025-12-31','Savings Account'),
            ('2','001',100,'2025-12-31','Savings Account'),
            ('3','001',50,'2025-12-31','Savings Account'),
            ('3','002',70,'2025-12-31','Savings Account'),
            ('4','001',1000,'2025-12-31','Savings Account'),
            ('5','001',2000,'2025-12-31','Savings Account'),
            ('6','001',3000,'2025-12-31','Savings Account'),
            ('7','001',NULL,'2025-12-31','Savings Account'),
            ('7',NULL,5000,'2025-12-31','Savings Account'),
            ('7','001',6000,'2024-12-31','Savings Account');
    ''')
    rows = [dict(row) for row in db.execute(DASHBOARD_METRICS['rm-best-by-branch'].sql, {'exec_date': '2025-12-31'})]
    assert [(r['branch_code'], r['rm_name'], r['deposit_balance_lcy']) for r in rows] == [
        ('001', 'RM A', 100), ('001', 'RM B', 100), ('002', 'RM C', 70),
    ]
    assert all(row['branch_rank'] == 1 for row in rows)
    assert all(row['deposit_customers'] == 1 for row in rows)


def test_rm_branch_answer_and_widget_are_grounded(monkeypatch):
    import app.main as main
    from app.config import settings
    from app.services import model_service

    monkeypatch.setattr(settings, 'auth_enabled', False)
    monkeypatch.setattr(model_service, 'generate_with_qwen', lambda *args, **kwargs: pytest.fail('No model needed'))
    rows = [
        {'branch_code': '001', 'branch_name': 'Branch A', 'rm_name': 'RM A', 'deposit_customers': 10, 'deposit_balance_lcy': 100, 'branch_rank': 1},
        {'branch_code': '002', 'branch_name': 'Branch B', 'rm_name': 'RM B', 'deposit_customers': 5, 'deposit_balance_lcy': 70, 'branch_rank': 1},
    ]

    def report(ids, cif, as_of_date, **kwargs):
        assert ids == ['rm-best-by-branch']
        return {ids[0]: {'title': 'Top RM by Branch', 'tool': 'RM_BEST_BY_BRANCH', 'rows': rows,
                         'source': 'oracle-thin', 'as_of_date': as_of_date, 'view': 'table', 'primary_measure': 'deposit_balance_lcy'}}

    monkeypatch.setattr(main, 'metric_results', report)
    response = main.create_app().test_client().post('/api/assistant/query', json={
        'prompt': 'Branchwise give me the best performing RM', 'dashboard_id': 'rm', 'cif': '1234',
    })
    assert response.status_code == 200
    body = response.get_json()
    assert body['widget_ids'] == ['rm-best-by-branch']
    assert body['datasets']['rm-best-by-branch']['view'] == 'table'
    assert 'Branch A' in body['summary'] and 'RM B' in body['summary']
    assert 'not overall RM performance' in body['summary']
    assert 'Descriptive analysis.' in body['summary']
    assert 'Prescriptive next steps.' in body['summary']
    assert 'account statistics' not in body['summary'].lower()


def test_bank_wide_rm_report_enforces_bank_reporting_access(monkeypatch):
    import time

    from app.config import settings
    from app.main import create_app

    monkeypatch.setattr(settings, 'auth_enabled', True)
    monkeypatch.setattr(settings, 'app_env', 'production')
    monkeypatch.setattr(settings, 'flask_secret_key', 'test-key-for-rm-access-control-' * 2)
    client = create_app().test_client()
    with client.session_transaction() as session:
        session['user'] = {'exp': time.time() + 3600, 'realm_access': {'roles': ['customer_360_all']}}
    response = client.post('/api/assistant/query', json={
        'prompt': 'Branchwise give me the best performing RM', 'dashboard_id': 'rm', 'cif': '1234',
    })
    assert response.status_code == 403


def test_detailed_analysis_covers_every_returned_report_and_missing_values():
    from app.services.conversation_service import _decision_support, _descriptive_analysis

    datasets = {str(index): {'title': f'Report {index}', 'tool': 'RM_DEPOSIT_HISTORY', 'source': 'oracle-thin',
                            'as_of_date': '2025-12-31', 'rows': [
                                {'exec_date': '2025-01-31', 'deposit_balance_lcy': 100},
                                {'exec_date': '2025-02-28', 'deposit_balance_lcy': 150},
                                {'exec_date': '2025-03-31', 'deposit_balance_lcy': None},
                            ]} for index in range(4)}
    datasets['missing'] = {'title': 'Unavailable report', 'source': 'unavailable', 'rows': [], 'message': 'Source unavailable.'}
    answer = _descriptive_analysis('Give detailed analysis', datasets)
    assert all(f'Report {index}' in answer for index in range(4))
    assert '2025-12-31' in answer and '+50.00%' in answer
    assert '1 rows have no finite value' in answer
    assert 'Source unavailable.' in answer
    assert 'equivalent prior period' in _decision_support('What should we do?', datasets)


def test_unsupported_rm_ranking_measure_requests_clarification(monkeypatch):
    from app.agents.assistant_graph import run_assistant_graph_full
    result = run_assistant_graph_full('Best RM per branch by NPL', 'rm', '1234', 'test-unsupported-rm')
    assert result['needs_metric_clarification']
    assert not result['widget_ids']
    assert 'not substituted' in result['summary']


def test_known_reports_cannot_be_hijacked_by_model_credit_classification(monkeypatch):
    from app.agents import assistant_graph
    monkeypatch.setattr(assistant_graph, 'classify_credit_intent', lambda *_: pytest.fail('Do not classify known reports'))
    for query in ['show credit history', 'show accounts and balances', 'If this customer is maintaining good balances, what can we offer him?']:
        result = assistant_graph.run_assistant_graph_full(query, 'customer-360', '1234', 'test-known-report')
        assert result['widget_ids']
        assert result['credit_intent'] == 'NONE'


def test_credit_history_uses_history_sources_and_preserves_unknown_days():
    from app.services.conversation_service import _fact, _quantity
    for dashboard in DASHBOARD_ALL_WIDGETS:
        assert keyword_route('show me the credit history', dashboard) == ['c360-credit-history', 'c360-loan-repayment']
    answer = _fact({'tool': 'CUSTOMER_CREDIT_HISTORY', 'title': 'Recorded Loan History', 'as_of_date': '2025-12-31', 'rows': [
        {'exec_date': '2025-11-30', 'od_days': 30}, {'exec_date': '2025-12-31', 'od_days': None},
    ]}, 'show credit history')
    assert '1 with positive days overdue' in answer
    assert '1 with unknown overdue days' in answer
    assert 'not a count of missed instalments' in answer
    assert '2025-11-30' in answer
    assert _quantity('od_days', 30, {'currency': 'MWK'}) == '30 days'


def test_amount_comparisons_require_currency_or_lcy():
    from app.services.conversation_service import _comparable
    assert not _comparable('total_outstanding', [({}, 100), ({}, 200)])
    assert not _comparable('total_outstanding', [({'currency': 'MWK'}, 100), ({'currency': 'USD'}, 200)])
    assert _comparable('deposit_balance_lcy', [({}, 100), ({}, 200)])
    assert _comparable('od_days', [({}, 1), ({}, 2)])
