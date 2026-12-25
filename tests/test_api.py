import io
from PIL import Image
from fastapi.testclient import TestClient
from src.api.main import create_app
from src.api.security import hash_password, seal, unseal
from src.api.files import pages_from_bytes


class MemoryBackend:
    def __init__(self):
        self.users = [dict(id=i,username=r,role=r,password_hash=hash_password('test-only-password')) for i,r in [(1001,'employee'),(1002,'contractor'),(2001,'analyst')]]
        self.rows={}; self.blobs={}
    def user(self,username=None,uid=None): return next((u for u in self.users if (u['id']==uid if uid is not None else u['username']==username)),None)
    def audit(self,e,u,a,d): self.rows[e]=dict(id=e,user_id=u,action=a,details=d)
    def event(self,e): return self.rows.get(e)
    def events(self): return list(self.rows.values())
    def put(self,b,e,d): self.blobs[b,e]=d
    def get(self,b,e): return self.blobs[b,e]
    def delete(self,b,e): self.blobs.pop((b,e),None)

class Pipeline:
    def inspect(self,path,context):
        return {'action': 'BLOCK' if context['destination']=='external' else 'ALLOW', 'risk_score':80 if context['destination']=='external' else 0}


def test_workflow():
    backend=MemoryBackend()
    with TestClient(create_app(backend,Pipeline(),b'j'*32,b'w'*32)) as c:
        def auth(role):
            r=c.post('/token',data={'username':role,'password':'test-only-password'}); assert r.status_code==200
            return {'Authorization':'Bearer '+r.json()['access_token']}
        employee=auth('employee'); analyst=auth('analyst'); contractor=auth('contractor')
        b=io.BytesIO(); Image.new('RGB',(1000,700),(230,230,230)).save(b,format='PNG')
        def inspect(dest,headers): return c.post('/inspect',data={'destination':dest},files={'file':('test.png',b.getvalue(),'image/png')},headers=headers)
        assert inspect('internal',{}).status_code==401
        assert inspect('internal',analyst).status_code==403
        allowed=inspect('internal',employee); assert allowed.status_code==200, allowed.text
        a=allowed.json(); assert a['action']=='ALLOW'
        assert c.get('/exports/'+a['event_id'],headers=employee).status_code==200
        assert c.get('/exports/'+a['event_id'],headers=contractor).status_code==404
        blocked=inspect('external',employee).json(); assert blocked['action']=='BLOCK'
        assert c.get('/exports/'+blocked['event_id'],headers=employee).status_code==404
        assert c.get('/audit',headers=employee).status_code==403
        assert len(c.get('/audit',headers=analyst).json())==2
        assert c.post('/inspect',data={'destination':'internal'},files={'file':('fake.png',b'not image')},headers=employee).status_code==422


def test_encryption():
    import pytest
    from cryptography.exceptions import InvalidTag
    blob=seal(b'demo',b'k'*32,'bucket/id'); assert unseal(blob,b'k'*32,'bucket/id')==b'demo'
    with pytest.raises(InvalidTag): unseal(blob,b'k'*32,'other/id')


def test_pdf():
    buf=io.BytesIO(); Image.new('RGB',(400,300),'white').save(buf,format='PDF')
    kind,pages=pages_from_bytes(buf.getvalue()); assert kind=='pdf' and len(pages)==1


def test_quarantine():
    class Quarantine(Pipeline):
        def inspect(self,path,context): return {'action':'QUARANTINE','risk_score':60}
    backend=MemoryBackend()
    with TestClient(create_app(backend,Quarantine(),b'j'*32,b'w'*32)) as c:
        token=c.post('/token',data={'username':'employee','password':'test-only-password'}).json()['access_token']; h={'Authorization':'Bearer '+token}
        b=io.BytesIO(); Image.new('RGB',(100,100),'white').save(b,format='PNG')
        r=c.post('/inspect',data={'destination':'internal'},files={'file':('x.png',b.getvalue())},headers=h).json()
        assert r['action']=='QUARANTINE' and ('dlp-quarantine',r['event_id']) in backend.blobs
        assert c.get('/exports/'+r['event_id'],headers=h).status_code==404
