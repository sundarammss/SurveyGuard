import json
from uuid import uuid4
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.auth import create_access_token
from app.database import Base, get_db
from app.models import (User, Workspace, Survey, Question, Response, Answer, AnalyticsOutbox,
    AnonymizationRun, AnonymizedResponse, RedactionReviewEvent)
from main import app


@pytest.fixture
def context(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.sqlite'}", connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    def database():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_db] = database
    try:
        with Session(engine, expire_on_commit=False) as db, TestClient(app) as client, \
             patch('app.services.fraud_detection.tasks.score_new_response.delay'), \
             patch('app.services.analytics.tasks.export_analytics_batch.delay'):
            workspace = Workspace(name='Field team')
            db.add(workspace); db.flush()
            users = [User(name=name, email=f'{name}@example.org', password_hash='unused', role=role,
                          workspace_id=workspace.id if name != 'outsider' else None)
                     for name, role in [('owner', 'organization'), ('reviewer', 'organization'), ('field', 'enumerator'), ('outsider', 'organization')]]
            db.add_all(users); db.flush()
            survey = Survey(title='Interview', created_by=users[0].id, workspace_id=workspace.id)
            db.add(survey); db.flush()
            question = Question(survey_id=survey.id, text='Address', type='free_text', order=1)
            db.add(question); db.commit()
            yield db, client, users, survey, question
    finally:
        app.dependency_overrides.clear(); engine.dispose()


def login(client, user):
    client.cookies.clear()
    client.cookies.set('access_token', create_access_token({'sub': str(user.id)}))


def test_offline_retry_conflicts_and_account_boundary(context):
    db, client, users, survey, question = context
    login(client, users[2])
    definition = client.get(f'/api/surveys/{survey.id}').json()['definition_fingerprint']
    body = {'submission_id': str(uuid4()), 'collected_by': users[2].id, 'definition_fingerprint': definition,
            'gps_available': True, 'gps_lat': 12.0, 'gps_lng': 77.0,
            'answers': [{'question_id': question.id, 'value': 'Fictional address'}]}
    url = f'/api/surveys/{survey.id}/responses'
    first = client.post(url, json=body)
    assert first.status_code == 201, first.text
    survey.title = 'Changed survey'; survey.is_active = False; db.commit()
    retry = client.post(url, json=body)
    assert retry.status_code == 201
    assert retry.json()['id'] == first.json()['id']
    assert db.query(Response).count() == db.query(Answer).count() == db.query(AnalyticsOutbox).count() == 1
    changed = {**body, 'answers': [{'question_id': question.id, 'value': 'Different answer'}]}
    assert client.post(url, json=changed).status_code == 409
    assert client.post(url, json={**body, 'submission_id': str(uuid4())}).status_code == 409
    login(client, users[1])
    assert client.post(url, json=body).status_code == 403
    login(client, users[3])
    assert client.post(url, json=body).status_code == 404


def test_redaction_review_masks_audits_and_blocks_release(context):
    db, client, users, survey, question = context
    run = AnonymizationRun(survey_id=survey.id, created_by=users[0].id, status='completed', k_threshold=2)
    db.add(run); db.flush()
    for _ in range(2):
        response = Response(survey_id=survey.id)
        db.add(response); db.flush()
        db.add(Answer(response_id=response.id, question_id=question.id, value='Rose Villa, Sample Nagar'))
        db.add(AnonymizedResponse(run_id=run.id, original_response_id=response.id, equivalence_class_key='same',
            anonymized_payload=json.dumps({'answers': [{'question_id': question.id, 'value': 'Rose Villa, Sample Nagar'}]})))
    db.commit()
    url = f'/api/anonymization-runs/{run.id}'
    login(client, users[3]); assert client.get(url + '/review').status_code == 404
    login(client, users[2]); assert client.get(url + '/review').status_code == 403
    login(client, users[1])
    review = client.get(url + '/review')
    assert review.headers['cache-control'] == 'no-store'
    assert review.json()['pending'] == 2
    fingerprint = client.get(url + '/release').json()['fingerprint']
    assert client.post(url + '/release/approve', json={'fingerprint': fingerprint}).status_code == 409
    rows = review.json()['items']
    for row in rows:
        endpoint = f'{url}/review/{row["id"]}'
        body = {'action': 'flag', 'expected_hash': row['hash'], 'reason': 'Address remains visible'}
        flagged = client.post(endpoint, json=body)
        assert flagged.status_code == 200
        assert client.post(endpoint, json={**body, 'action': 'review'}).status_code == 409
        body['expected_hash'] = flagged.json()['hash']
        masked = client.post(endpoint, json={**body, 'action': 'mask', 'field': f'answer:{question.id}'})
        assert masked.status_code == 200, masked.text
        assert masked.json()['status'] == 'unreviewed'
        assert client.post(endpoint, json={**body, 'action': 'review'}).status_code == 409
        assert client.post(endpoint, json={**body, 'action': 'review', 'expected_hash': masked.json()['hash']}).status_code == 200
    release = client.get(url + '/release').json()
    assert release['review']['complete']
    assert client.post(url + '/release/approve', json={'fingerprint': release['fingerprint']}).status_code == 200
    exported = client.get(url + '/download?format=json')
    assert exported.status_code == 200
    assert 'Rose Villa' not in exported.text
    assert '<REDACTED_BY_REVIEW>' in exported.text
    assert db.query(RedactionReviewEvent).count() == 6
    row = client.get(url + '/review').json()['items'][0]
    assert client.post(f'{url}/review/{row["id"]}', json={'action': 'exclude', 'expected_hash': row['hash'], 'reason': 'Withhold row'}).status_code == 200
    assert client.get(url + '/release').json()['eligible_rows'] == 0
    assert client.get(url + '/download').status_code == 409


def test_simultaneous_submission_retries_create_one_response(context):
    from concurrent.futures import ThreadPoolExecutor
    db, client, users, survey, question = context
    login(client, users[2])
    body = {'submission_id': str(uuid4()), 'collected_by': users[2].id,
            'gps_available': True, 'gps_lat': 12.0, 'gps_lng': 77.0,
            'answers': [{'question_id': question.id, 'value': 'Concurrent retry'}]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(f'/api/surveys/{survey.id}/responses', json=body), range(2)))
    assert [result.status_code for result in results] == [201, 201]
    assert results[0].json()['id'] == results[1].json()['id']
    assert db.query(Response).count() == db.query(Answer).count() == db.query(AnalyticsOutbox).count() == 1
