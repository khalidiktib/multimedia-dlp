"""Check container health and RBAC without adding audit events or logging credentials."""
import os
import httpx


def main():
    with httpx.Client(base_url='http://127.0.0.1:8001',timeout=30) as c:
        health=c.get('/health'); health.raise_for_status()
        print('Container health:',health.json())
        for role in ('employee','analyst'):
            response=c.post('/token',data={'username':role,'password':os.environ[f'DLP_{role.upper()}_PASSWORD']})
            response.raise_for_status()
            headers={'Authorization':'Bearer '+response.json()['access_token']}
            audit=c.get('/audit',headers=headers)
            expected=403 if role=='employee' else 200
            assert audit.status_code==expected, audit.status_code
            print(f'{role} authentication: 200 | audit: {audit.status_code}')
        anonymous=c.get('/audit'); assert anonymous.status_code==401
        print('Anonymous audit: 401')
        print('Container API smoke test: PASS')

if __name__=='__main__': main()
