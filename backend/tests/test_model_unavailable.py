import time

import pytest

from app.config import settings
from app.main import create_app
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS


def test_missing_model_does_not_claim_training(monkeypatch):
    from app.services import conversation_service
    monkeypatch.setattr(conversation_service, 'generate_with_qwen', lambda *args, **kwargs: None)
    reply, narrated = conversation_service.open_ended_banking_reply(
        'Discuss potential tradeoffs in a banking strategy', 'customer-360', '2025-12-31',
    )
    assert not narrated
    assert 'did not return an answer' in reply
    assert 'training' not in reply.lower()
    assert 'busy' not in reply.lower()


@pytest.mark.parametrize('dashboard', DASHBOARD_ALL_WIDGETS)
def test_signed_in_show_everything_needs_no_model(monkeypatch, dashboard):
    import app.main as main
    from app.agents import assistant_graph
    from app.services import model_service

    def no_model(*args, **kwargs):
        pytest.fail('Show everything must not call LLM or embeddings')

    monkeypatch.setattr(settings, 'auth_enabled', True)
    monkeypatch.setattr(settings, 'app_env', 'development')
    monkeypatch.setattr(model_service, 'generate_with_qwen', no_model)
    monkeypatch.setattr(assistant_graph, 'generate_with_qwen', no_model)
    monkeypatch.setattr(assistant_graph, 'embed_with_bge', no_model)

    def unavailable_reports(ids, cif, as_of_date, **kwargs):
        return {wid: {'title': wid, 'tool': '', 'rows': [], 'source': 'unavailable',
                      'as_of_date': as_of_date, 'message': 'The Oracle connection is not configured.'} for wid in ids}

    monkeypatch.setattr(main, 'metric_results', unavailable_reports)
    client = create_app().test_client()
    with client.session_transaction() as session:
        session['user'] = {'exp': time.time() + 3600, 'realm_access': {'roles': ['analyst', 'bank_reporting', 'customer_360_all']}}
    body = {'prompt': 'show everything', 'cif': '1234', 'dashboard_id': dashboard, 'as_of_date': '2025-12-31'}
    response = client.post('/api/assistant/query', json=body)
    assert response.status_code == 200
    result = response.get_json()
    assert result['widget_ids'] == DASHBOARD_ALL_WIDGETS[dashboard]
    assert not result['used_fallback']
    assert len(result['datasets']) == len(result['widget_ids'])
    assert 'training' not in result['summary'].lower()
    # A subsequent request carries the entire previously opened dashboard.
    response = client.post('/api/assistant/query', json={**body, 'previous_metric_ids': result['widget_ids']})
    assert response.status_code == 200
