import os, sys, tempfile
from pathlib import Path
root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / 'backend'))
tmp = tempfile.mkdtemp(prefix='surveyguard-browser-db-')
os.environ['DATABASE_URL'] = 'sqlite:///' + tmp + '/test.sqlite'
os.environ['ANALYTICS_DATA_DIR'] = tmp + '/analytics'
os.environ['SECRET_KEY'] = 'browser-test-only-secret-at-least-32-bytes'
from main import app
from app.database import Base, engine, SessionLocal
from app.models import User, Workspace, Survey, Question, Response, Answer, AnonymizationRun, AnonymizedResponse, SubmissionReceipt
from app.auth import hash_password
from app.services.fraud_detection.tasks import score_new_response
from app.services.analytics.tasks import export_analytics_batch
score_new_response.delay = lambda *args: None
export_analytics_batch.delay = lambda *args: None
Base.metadata.create_all(engine)
with SessionLocal() as db:
    workspace = Workspace(name='Browser Test Workspace'); db.add(workspace); db.flush()
    for name, role in [('field', 'enumerator'), ('owner', 'organization'), ('reviewer', 'organization')]:
        db.add(User(name=name, email=f'{name}@example.org', role=role, workspace_id=workspace.id, password_hash=hash_password('test-password-123')))
    db.flush()
    survey = Survey(title='Offline Test Survey', description='Fictional browser test survey', created_by=2, workspace_id=workspace.id)
    db.add(survey); db.flush()
    db.add_all([Question(survey_id=survey.id, text='What is your fictional address?', type='free_text', order=1), Question(survey_id=survey.id, text='What feedback would you share?', type='free_text', order=2)])
    db.flush()
    run = AnonymizationRun(survey_id=survey.id, created_by=2, status='completed', k_threshold=2)
    db.add(run); db.flush()
    for _ in range(2):
        response = Response(survey_id=survey.id); db.add(response); db.flush()
        db.add(Answer(response_id=response.id, question_id=1, value='Rose Villa, Sample Nagar'))
        db.add(AnonymizedResponse(run_id=run.id, original_response_id=response.id, equivalence_class_key='same', anonymized_payload='{"answers":[{"question_id":1,"value":"Rose Villa, Sample Nagar"}]}'))
    db.commit()
from fastapi.responses import FileResponse
from fastapi import HTTPException
@app.get('/api/_test/count')
def count():
    with SessionLocal() as db:
        return {'receipts': db.query(SubmissionReceipt).count()}
@app.get('/{path:path}')
def static(path: str):
    if path.startswith('api/'):
        raise HTTPException(404)
    dist = (root / 'frontend' / 'dist').resolve()
    file = (dist / path).resolve()
    if file.is_relative_to(dist) and file.is_file():
        return FileResponse(file)
    return FileResponse(dist / 'index.html')
if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=int(os.environ.get('SURVEYGUARD_TEST_PORT', '8768')), log_level='warning')
