from datetime import datetime, timezone
import json
import pytest
from scripts.sync_siem import project, bulk_payload


def row(**kwargs):
    return dict(id='958d6998-4462-469b-b821-6d38293acf57', created_at=datetime.now(timezone.utc), action='BLOCK', role='employee', destination='external', file_type='image', risk_score=98, processing_seconds=.3, **kwargs)


def test_allowlist():
    result = project(row(user_id=1001, text='private', password='secret'))
    assert result['risk_score'] == 98
    assert not {'user_id','text','password'} & result.keys()


def test_severity():
    assert project(row())['severity'] == 'critical'
    assert project(row())['is_alert'] is True
    r = row(); r['action']='ALLOW'
    assert project(r)['is_alert'] is False


def test_unknown_action():
    r = row(); r['action']='unknown'
    with pytest.raises(ValueError): project(r)


def test_invalid_values():
    r = row(); r.update(role='private string', risk_score=150, processing_seconds=float('nan'))
    assert not {'role','risk_score','processing_seconds'} & project(r).keys()


def test_investigation():
    r = row(); r.update(action='INVESTIGATE', role='analyst', destination=None, risk_score=None, file_type=None, processing_seconds=None)
    e = project(r)
    assert e['role']=='analyst' and 'risk_score' not in e and not e['is_alert']


def test_idempotent_bulk_id():
    e = project(row())
    payload = bulk_payload([e])
    assert payload.endswith('\n')
    assert json.loads(payload.splitlines()[0])['index']['_id'] == e['event_id']
    assert json.loads(payload.splitlines()[1]) == e
