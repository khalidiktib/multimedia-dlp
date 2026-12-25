import logging
import json
import os
import tempfile
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Depends, File, Form, HTTPException, UploadFile
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import Response
from .files import MAX_BYTES, pages_from_bytes, make_export
from .security import check_password, hash_password, issue_token, read_token

ACTIONS = ('ALLOW', 'ALERT', 'QUARANTINE', 'BLOCK')


def create_app(backend=None, pipeline=None, jwt_key=None, watermark_key=None):
    lock = threading.Lock()
    dummy_hash = hash_password('not-a-user')

    @asynccontextmanager
    async def lifespan(app):
        if backend is None:
            from .storage import Backend
            app.state.backend = Backend()
            app.state.backend.initialize()
        else: app.state.backend = backend
        if pipeline is None:
            from src.policy.pipeline import DLPPipeline
            app.state.pipeline = DLPPipeline()
        else: app.state.pipeline = pipeline
        app.state.jwt_key = jwt_key or bytes.fromhex(os.environ['DLP_JWT_KEY'])
        if len(app.state.jwt_key) < 32: raise ValueError('JWT key too short')
        if watermark_key is None:
            from src.watermark.codec import load_key
            app.state.watermark_key = load_key()
        else: app.state.watermark_key = watermark_key
        yield

    app = FastAPI(title='Multimedia DLP', version='0.7.0', lifespan=lifespan)
    oauth = OAuth2PasswordBearer(tokenUrl='token')

    def current_user(token: str = Depends(oauth)):
        try: uid = read_token(token, app.state.jwt_key)
        except Exception: raise HTTPException(401, 'Invalid or expired token', headers={'WWW-Authenticate':'Bearer'})
        user = app.state.backend.user(uid=uid)
        if not user: raise HTTPException(401, 'Unknown user')
        return user

    def operator(user=Depends(current_user)):
        if user['role'] not in ('employee', 'contractor'): raise HTTPException(403, 'Operator role required')
        return user

    def analyst(user=Depends(current_user)):
        if user['role'] != 'analyst': raise HTTPException(403, 'Analyst role required')
        return user

    @app.get('/health')
    def health(): return {'status': 'ready'}

    @app.post('/token')
    def login(form: OAuth2PasswordRequestForm = Depends()):
        user = app.state.backend.user(username=form.username)
        ok = check_password(form.password, user['password_hash'] if user else dummy_hash)
        if not user or not ok: raise HTTPException(401, 'Invalid credentials', headers={'WWW-Authenticate':'Bearer'})
        return {'access_token': issue_token(user['id'], app.state.jwt_key), 'token_type': 'bearer'}

    @app.post('/inspect')
    def inspect(file: UploadFile = File(...), destination: Literal['internal','external'] = Form(...), user=Depends(operator)):
        start = time.perf_counter()
        raw = file.file.read(MAX_BYTES + 1)
        file.file.close()
        if len(raw) > MAX_BYTES: raise HTTPException(413, 'File too large')
        results = []
        with lock:
            try: kind, pages = pages_from_bytes(raw)
            except Exception: raise HTTPException(422, 'Invalid or unsupported file')
            with tempfile.TemporaryDirectory() as tmp:
                for i, page in enumerate(pages):
                    path = Path(tmp) / f'{i}.png'; page.save(path)
                    try:
                        r = app.state.pipeline.inspect(path, {'destination': destination, 'role': user['role']})
                        if r['action'] not in ACTIONS: raise ValueError('Unknown action')
                        # Explicit allowlist; never persist OCR text or raw entities.
                        results.append({k:r[k] for k in ('action','risk_score','entity_counts','classification','screen_detection','analysis_errors','policy_version','reasons','processing_seconds') if k in r})
                    except Exception:
                        results.append({'action':'QUARANTINE','risk_score':0,'analysis_errors':['pipeline_failed']})
            action = max((r['action'] for r in results), key=ACTIONS.index)
            event_id = str(uuid.uuid4()); bucket = None; blob = None; media = None; name = None
            if action in ('ALLOW','ALERT'):
                try:
                    blob, media, name = make_export(pages, user['id'], int(time.time()), app.state.watermark_key)
                    bucket = 'dlp-exports'
                except Exception:
                    action = 'QUARANTINE'; results.append({'action':action,'analysis_errors':['watermark_failed']})
            if action == 'QUARANTINE': bucket, blob = 'dlp-quarantine', raw
        details = {'destination': destination, 'role': user['role'], 'file_type':kind, 'page_count':len(pages),
                   'risk_score':max(r.get('risk_score',0) for r in results), 'pages':results,
                   'export_media':media if action in ('ALLOW','ALERT') else None,
                   'export_name':name if action in ('ALLOW','ALERT') else None,
                   'processing_seconds':round(time.perf_counter()-start,4)}
        try:
            if bucket: app.state.backend.put(bucket,event_id,blob)
            app.state.backend.audit(event_id,user['id'],action,details)
        except Exception:
            if bucket:
                try: app.state.backend.delete(bucket,event_id)
                except Exception:
                    logging.getLogger(__name__).error(
                        "Storage rollback failed for event %s",
                        event_id
                    )
            raise HTTPException(503,'Storage or audit unavailable; export denied')
        print(json.dumps({'event':'dlp_decision','event_id':event_id,'user_id':user['id'],'action':action,**details}), flush=True)
        return {'event_id':event_id,'action':action,'export_available':action in ('ALLOW','ALERT'),**details}

    @app.get('/exports/{event_id}')
    def export(event_id: uuid.UUID, user=Depends(operator)):
        event = app.state.backend.event(str(event_id))
        if not event or event['user_id'] != user['id'] or event['action'] not in ('ALLOW','ALERT'):
            raise HTTPException(404,'Export unavailable')
        try: data = app.state.backend.get('dlp-exports',str(event_id))
        except Exception: raise HTTPException(503,'Export storage unavailable')
        return Response(data, media_type=event['details']['export_media'], headers={'Content-Disposition':f'attachment; filename="{event["details"]["export_name"]}"','Cache-Control':'no-store'})

    @app.get('/audit')
    def audit(user=Depends(analyst)): return app.state.backend.events()

    @app.post('/investigate')
    def investigate(file: UploadFile=File(...), user=Depends(analyst)):
        raw = file.file.read(MAX_BYTES + 1); file.file.close()
        if len(raw)>MAX_BYTES: raise HTTPException(413,'File too large')
        with lock:
            try:
                import numpy as np
                from src.watermark.codec import extract
                kind,pages=pages_from_bytes(raw)
                if kind != 'image': raise ValueError('Image required')
                result=extract(np.array(pages[0]),app.state.watermark_key)
            except Exception: raise HTTPException(422,'Invalid investigation image')
        event_id=str(uuid.uuid4())
        try: app.state.backend.audit(event_id,user['id'],'INVESTIGATE',{'authenticated':result['authenticated']})
        except Exception: raise HTTPException(503,'Audit unavailable')
        return result

    return app


app = create_app()
