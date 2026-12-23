import pytest

from app.services.credit_assessment import calculate_emi
from app.services.credit_policy import assess_with_policy
from app.services.credit_simulation import simulation_assessment

PROMPT = 'Assume monthly income is MWK 600000, existing monthly obligations are MWK 270000, loan amount is MWK 5000000 at 12% for 48 months.'


def test_handover_scenario_and_followup():
    first = simulation_assessment(PROMPT)
    assert first['proposed_emi'] == 131669.18
    assert first['status'] == 'POLICY_BREACH'
    next_result = simulation_assessment('What if we increase the tenure to 60 months?', [{'role': 'user', 'content': PROMPT}])
    assert next_result['proposed_emi'] == 111222.24
    assert next_result['maximum_affordable_principal'] == 4045953.46
    assert next_result['loan_approval'] is None
    assert next_result['human_review_required'] is True


def test_zero_rate_boundaries_and_stress():
    assert calculate_emi(12000, 0, 12) == 1000
    result = assess_with_policy(10000, 0, 72000, 0, 12)
    assert result['projected_foir'] == 60
    assert result['status'] == 'REVIEW_REQUIRED'
    assert result['maximum_affordable_principal'] == 72000
    assert assess_with_policy(10000, 0, 72001, 0, 12)['status'] == 'POLICY_BREACH'
    assert assess_with_policy(10000, 0, 48000, 0, 12)['status'] == 'AFFORDABILITY_CHECK_PASSED'
    assert assess_with_policy(10000, 0, 60000, 0, 12)['status'] == 'REVIEW_REQUIRED'


@pytest.mark.parametrize('field,value', [('monthly_income', -1), ('existing_obligations', -1), ('annual_rate', -1), ('tenure_months', 1.5), ('tenure_months', 601), ('monthly_income', float('inf'))])
def test_invalid_inputs(field, value):
    values = dict(monthly_income=600000, existing_obligations=270000, loan_amount=5000000, annual_rate=12, tenure_months=48)
    values[field] = value
    result = assess_with_policy(**values)
    assert result['status'] == 'INVALID_INPUT'
    assert result['loan_approval'] is None


@pytest.mark.parametrize('prompt', [PROMPT.replace('600000', '-600000'), PROMPT.replace('12%', '-12%'), PROMPT.replace('48 months', '1.5 months'), PROMPT.replace('MWK', 'USD')])
def test_parser_does_not_turn_invalid_inputs_into_valid_scenarios(prompt):
    assert simulation_assessment(prompt)['status'] == 'INVALID_INPUT'


def test_missing_conflicting_and_unrelated_context():
    assert simulation_assessment(PROMPT.replace('600000', '1e6'))['status'] == 'INSUFFICIENT_DATA'
    assert simulation_assessment(PROMPT + ' monthly income is MWK 900000')['status'] == 'INSUFFICIENT_DATA'
    result = simulation_assessment('What if we increase the tenure to 60 months?', [{'role': 'user', 'content': PROMPT}, {'role': 'user', 'content': 'Show accounts'}])
    assert result['status'] == 'INSUFFICIENT_DATA'
    assert 'monthly_income' in result['missing_fields']


def test_live_evidence_is_never_implicitly_verified(monkeypatch):
    from app.services import credit_widget
    monkeypatch.setattr(credit_widget, 'fetch_credit_evidence', lambda *_: {'income': [{'salary': 600000}], 'loans': [{'od_days': 0}], 'flags': []})
    result = credit_widget.credit_widget_assessment('Can they afford a new loan?', [], 'test', '2025-12-31')
    assert result['status'] == 'INSUFFICIENT_DATA'
    assert 'monthly_income' not in result
    assert 'external_liabilities' in result['missing_fields']
    assert all(not row['verified'] for row in result['evidence'])


def test_explicit_simulation_does_not_call_llm(monkeypatch):
    from app.services import model_service
    from app.services.credit_intent import classify_credit_intent
    monkeypatch.setattr(model_service, 'generate_with_qwen', lambda *args, **kwargs: pytest.fail('No LLM needed'))
    assert classify_credit_intent(PROMPT) == 'LOAN_SIMULATION'
    assert classify_credit_intent('Can this customer afford another loan?') == 'LOAN_AFFORDABILITY'


def test_session_one_hour_cap(monkeypatch):
    from app import auth
    monkeypatch.setattr(auth.time, 'time', lambda: 3600)
    assert auth._is_session_expired({'exp': 3600})
    assert not auth._is_session_expired({'exp': 3601})


def test_credit_response_contract_and_authorization(monkeypatch):
    from app.config import settings
    from app.main import create_app
    monkeypatch.setattr(settings, 'auth_enabled', False)
    client = create_app().test_client()
    body = {'prompt': PROMPT, 'cif': '1234', 'as_of_date': '2025-12-31'}
    result = client.post('/api/assistant/demo', json=body)
    assert result.status_code == 200
    assessment = result.get_json()['credit_assessment']
    assert assessment['source_mode'] == 'HYPOTHETICAL'
    assert assessment['proposed_emi'] == 131669.18
    monkeypatch.setattr(settings, 'auth_enabled', True)
    assert client.post('/api/assistant/query', json=body).status_code == 401


@pytest.mark.parametrize('prompt', [
    'Customer is asking for another personal loan, can we give me. Will he be able to repay it',
    'Customer wants another personal loan. Can we give it to them?',
    'Customer is asking for another personal loan can we give him one?',
    'should i give him a loan?',
    'Can we offer this customer a loan?',
    'Is he eligible for a loan?',
    'can i afford to give him a new loan?',
])
def test_screenshot_question_always_returns_assessment_and_widget_without_llm(monkeypatch, prompt):
    from app.config import settings
    from app.main import create_app
    from app.services import credit_widget, model_service
    monkeypatch.setattr(settings, 'auth_enabled', False)
    monkeypatch.setattr(model_service, 'generate_with_qwen', lambda *args, **kwargs: pytest.fail('Credit route must work without LLM'))
    monkeypatch.setattr(credit_widget, 'fetch_credit_evidence', lambda *_: {
        'income': [], 'loans': [{'od_days': 0}, {'od_days': None}], 'flags': ['INCOME_NO_RECORDS'],
    })
    response = create_app().test_client().post('/api/assistant/query', json={
        'prompt': prompt, 'cif': '1234', 'as_of_date': '2025-12-31',
    })
    assert response.status_code == 200
    body = response.get_json()
    assessment = body['credit_assessment']
    assert assessment['status'] == 'INSUFFICIENT_DATA'
    assert assessment['source_mode'] == 'LIVE_EVIDENCE'
    assert assessment['snapshot_overdue_unknown_records'] == 1
    assert body['summary'] == assessment['explanation']
    assert 'not enough verified information' in body['summary']
    assert 'complete repayment history' in body['summary']
    assert 'income no records' in body['summary']
    assert 'external debts' in body['summary']
    assert 'What the data shows' not in body['summary']
    assert assessment['loan_approval'] is None


def test_hypothetical_answer_explains_figures_and_limits():
    from app.services.credit_widget import credit_widget_assessment
    result = credit_widget_assessment(PROMPT, [], None, '2025-12-31')
    answer = result['explanation']
    assert 'exceeds the demonstration affordability limit' in answer
    assert '131,669.18' in answer
    assert '66.94%' in answer
    assert '20% income reduction' in answer
    assert 'exclude fees and living expenses' in answer


def test_credit_evidence_checks_all_income_sources_and_isolates_failure(monkeypatch):
    from app.services import credit_widget, customer_repository

    monkeypatch.setattr(customer_repository, 'is_reporting_configured', lambda: True)

    def source(tool, params):
        if tool == 'CREDIT_RECORDED_INCOME':
            raise RuntimeError('source unavailable')
        if tool == 'CREDIT_PROFILE_INCOME':
            return [{'salary': 600000, 'other_income': None}]
        if tool == 'CREDIT_NBS_PROFILE_INCOME':
            return [{'salary': 600000, 'other_income': 0}]
        if tool == 'CREDIT_LOAN_EVIDENCE':
            return [{'od_days': 0}]
        return []

    monkeypatch.setattr(customer_repository, 'execute_approved_query', source)
    evidence = customer_repository.fetch_credit_evidence('test', '2025-12-31')
    assert evidence['profile_income'][0]['salary'] == 600000
    assert evidence['nbs_income'][0]['salary'] == 600000
    assert 'PROFESSIONAL_INCOME_QUERY_FAILED' in evidence['flags']
    monkeypatch.setattr(credit_widget, 'fetch_credit_evidence', lambda *_: evidence)
    result = credit_widget.credit_widget_assessment('Should I give him a loan?', [], 'test', '2025-12-31')
    assert result['status'] == 'INSUFFICIENT_DATA'
    assert 'monthly_income' not in result
    assert any(item['source'] == 'CREDIT_NBS_PROFILE_INCOME' and item['observations'][0]['salary'] == 600000 for item in result['evidence'])
