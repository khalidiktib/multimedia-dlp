import pytest
from src.policy.engine import decide, load_policy


@pytest.fixture
def policy():
    return load_policy()


def run(policy, label='neutral', confidence=.99, counts=None, moire=False, destination='internal', role='employee', errors=()):
    return decide({'label': label, 'confidence': confidence}, counts or {},
                  {'is_screen_photo': moire}, {'destination': destination, 'role': role}, policy, errors)


def test_neutral_internal_allowed(policy):
    assert run(policy)['action'] == 'ALLOW'


def test_neutral_external_alert(policy):
    assert run(policy, destination='external')['action'] == 'ALERT'


def test_document_internal_quarantined(policy):
    result = run(policy, label='sensitive_document', counts={'CIN': 1, 'EMAIL': 1, 'PHONE': 1, 'IBAN': 1})
    assert (result['risk_score'], result['action']) == (63, 'QUARANTINE')


def test_document_external_blocked(policy):
    result = run(policy, label='sensitive_document', counts={'CIN': 1, 'EMAIL': 1, 'PHONE': 1, 'IBAN': 1}, destination='external')
    assert (result['risk_score'], result['action']) == (88, 'BLOCK')


def test_repeated_entities_count_once(policy):
    assert run(policy, counts={'CIN': 99})['risk_score'] == 12


def test_moire_alone_not_blocked(policy):
    assert run(policy, moire=True)['action'] == 'ALLOW'


def test_low_confidence_alert(policy):
    assert run(policy, confidence=.5)['action'] == 'ALERT'


def test_unknown_context_quarantined(policy):
    assert run(policy, destination='unknown')['action'] == 'QUARANTINE'


def test_analysis_failure_quarantined(policy):
    assert run(policy, errors=['ocr_failed'])['action'] == 'QUARANTINE'


def test_score_capped(policy):
    result = run(policy, label='screen_photo', counts={key: 1 for key in policy['entity_weights']}, moire=True, destination='external', role='contractor')
    assert (result['risk_score'], result['action']) == (100, 'BLOCK')


def test_failure_does_not_downgrade_block(policy):
    result = run(policy, label='sensitive_document', counts={'CIN': 1, 'IBAN': 1, 'RIB': 1}, destination='external', errors=['fft_failed'])
    assert result['action'] == 'BLOCK'
