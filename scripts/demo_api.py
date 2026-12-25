"""Exercise the running local API with synthetic data only; no secrets printed."""
import io
import os
from pathlib import Path
import httpx
from PIL import Image

BASE='http://127.0.0.1:8000'


def main():
    with httpx.Client(base_url=BASE,timeout=90) as c:
        def login(role):
            r=c.post('/token',data={'username':role,'password':os.environ[f'DLP_{role.upper()}_PASSWORD']}); r.raise_for_status()
            return {'Authorization':'Bearer '+r.json()['access_token']}
        employee=login('employee'); analyst=login('analyst'); contractor=login('contractor')
        print('Authentication: employee, contractor, analyst OK')
        neutral=sorted(Path('data/synthetic/val/neutral').glob('*.png'))[0]
        sensitive=sorted(Path('data/synthetic/val/sensitive_document').glob('*.png'))[0]
        def inspect(data, name, destination, headers):
            r=c.post('/inspect',data={'destination':destination},files={'file':(name,data)},headers=headers); r.raise_for_status()
            result=r.json(); print(f'{name} / {destination}: score={result["risk_score"]} action={result["action"]} export={result["export_available"]} id={result["event_id"]}')
            return result
        exported=None
        for path, dest in [(neutral,'internal'),(neutral,'external'),(sensitive,'internal'),(sensitive,'external')]:
            r=inspect(path.read_bytes(),path.parent.name+'.png',dest,employee)
            url='/exports/'+r['event_id']; response=c.get(url,headers=employee)
            print('  Export HTTP:',response.status_code)
            assert response.status_code==(200 if r['export_available'] else 404)
            if r['action']=='ALLOW':
                exported=response.content
                print('  Cross-user export HTTP:',c.get(url,headers=contractor).status_code)
        if exported is not None:
            r=c.post('/investigate',files={'file':('export.png',exported)},headers=analyst); r.raise_for_status(); print('Investigation:',r.json())
            out=Path('data/processed/api'); out.mkdir(parents=True,exist_ok=True); (out/'demo_export.png').write_bytes(exported)
        pdf=io.BytesIO()
        with Image.open(sensitive) as im: im.convert('RGB').save(pdf,format='PDF')
        inspect(pdf.getvalue(),'synthetic.pdf','external',employee)
        print('Employee audit HTTP:',c.get('/audit',headers=employee).status_code)
        r=c.get('/audit',headers=analyst); r.raise_for_status(); print('Analyst audit HTTP: 200; events:',len(r.json()))
        print('Anonymous audit HTTP:',c.get('/audit').status_code)

if __name__=='__main__': main()
