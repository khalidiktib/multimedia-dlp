"""Local DLP SIEM: explicit field allowlist, read-only DB view, idempotent indexing."""
import argparse
import json
import math
import os
import time
from pathlib import Path
from uuid import UUID

import httpx

INDEX = 'dlp-events-v1'
URL = 'http://127.0.0.1:9200'
SEVERITIES = {'ALLOW':'info', 'ALERT':'medium', 'QUARANTINE':'high',
              'BLOCK':'critical', 'INVESTIGATE':'info'}


def project(row):
    action = row['action']
    if action not in SEVERITIES:
        raise ValueError('Unexpected action')
    event = {'@timestamp':row['created_at'].isoformat(), 'event_id':str(UUID(str(row['id']))),
             'action':action, 'severity':SEVERITIES[action],
             'is_alert':action in ('ALERT','QUARANTINE','BLOCK')}
    for key, allowed in {'role':('employee','contractor','analyst'),
                         'destination':('internal','external'),
                         'file_type':('image','pdf')}.items():
        if row.get(key) in allowed:
            event[key] = row[key]
    score = row.get('risk_score')
    if isinstance(score, int) and not isinstance(score, bool) and 0 <= score <= 100:
        event['risk_score'] = score
    elapsed = row.get('processing_seconds')
    if isinstance(elapsed, (float,int)) and not isinstance(elapsed,bool) and math.isfinite(elapsed) and elapsed >= 0:
        event['processing_seconds'] = elapsed
    return event


def connect(admin=False):
    import psycopg2
    return psycopg2.connect(host='127.0.0.1', port=5433, dbname='dlp',
        user='dlp' if admin else 'dlp_siem_reader',
        password=os.environ['DLP_DB_PASSWORD' if admin else 'DLP_SIEM_PG_PASSWORD'], connect_timeout=5)


def client(admin=False):
    return httpx.Client(base_url=URL, auth=('elastic' if admin else 'dlp_writer',
        os.environ['DLP_ELASTIC_PASSWORD' if admin else 'DLP_SIEM_WRITER_PASSWORD']), timeout=20)


def setup():
    from psycopg2 import sql
    with client(True) as c:
        c.get('/').raise_for_status()
        c.post('/_security/user/kibana_system/_password', json={'password':os.environ['DLP_KIBANA_PASSWORD']}).raise_for_status()
        exists = c.head('/'+INDEX)
        if exists.status_code == 404:
            mapping = json.loads(Path('monitoring/siem_mapping.json').read_text())
            c.put('/'+INDEX, json=mapping).raise_for_status()
        else:
            exists.raise_for_status()
        c.put('/_security/role/dlp_ingest', json={'cluster':[], 'indices':[{'names':[INDEX], 'privileges':['index','read','view_index_metadata','maintenance']}]}).raise_for_status()
        c.put('/_security/user/dlp_writer', json={'password':os.environ['DLP_SIEM_WRITER_PASSWORD'], 'roles':['dlp_ingest']}).raise_for_status()
    conn = connect(True)
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname='dlp_siem_reader'")
            if cur.fetchone() is None:
                cur.execute('CREATE ROLE dlp_siem_reader LOGIN')
            cur.execute(sql.SQL('ALTER ROLE dlp_siem_reader PASSWORD {}').format(sql.Literal(os.environ['DLP_SIEM_PG_PASSWORD'])))
            cur.execute('''CREATE OR REPLACE VIEW public.dlp_siem_events AS
                SELECT id, created_at, action,
                CASE WHEN action='INVESTIGATE' THEN 'analyst' ELSE details->>'role' END AS role,
                details->>'destination' AS destination,
                details->>'file_type' AS file_type,
                CASE WHEN jsonb_typeof(details->'risk_score')='number' THEN (details->>'risk_score')::int END AS risk_score,
                CASE WHEN jsonb_typeof(details->'processing_seconds')='number' THEN (details->>'processing_seconds')::float8 END AS processing_seconds
                FROM public.dlp_audit''')
            cur.execute('GRANT CONNECT ON DATABASE dlp TO dlp_siem_reader')
            cur.execute('GRANT USAGE ON SCHEMA public TO dlp_siem_reader')
            cur.execute('GRANT SELECT ON public.dlp_siem_events TO dlp_siem_reader')
    finally:
        conn.close()
    print('Elasticsearch index, Kibana credentials and read-only PostgreSQL view configured')


def bulk_payload(events):
    lines = []
    for e in events:
        lines.extend([json.dumps({'index':{'_index':INDEX,'_id':e['event_id']}}), json.dumps(e)])
    return '\n'.join(lines)+'\n' if lines else ''


def sync():
    from psycopg2.extras import RealDictCursor
    conn = connect()
    total = 0
    try:
        conn.set_session(readonly=True)
        with conn, conn.cursor(name='siem_export', cursor_factory=RealDictCursor) as cur, client() as c:
            cur.execute('SELECT * FROM public.dlp_siem_events ORDER BY created_at, id')
            while True:
                rows = cur.fetchmany(250)
                if not rows:
                    break
                payload = bulk_payload([project(row) for row in rows])
                response = c.post('/_bulk', params={'refresh':'wait_for'}, content=payload,
                    headers={'Content-Type':'application/x-ndjson'})
                response.raise_for_status()
                if response.json().get('errors'):
                    raise RuntimeError('Bulk indexing reported errors; inspect Elasticsearch locally')
                total += len(rows)
            count = c.get('/'+INDEX+'/_count'); count.raise_for_status()
            result = c.post('/'+INDEX+'/_search', json={'size':0,'aggs':{'actions':{'terms':{'field':'action','size':10}}}})
            result.raise_for_status()
            print(f'PostgreSQL events synchronized: {total} | Elasticsearch documents: {count.json()["count"]}', flush=True)
            for bucket in result.json()['aggregations']['actions']['buckets']:
                print(f'{bucket["key"]}: {bucket["doc_count"]}', flush=True)
    finally:
        conn.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--setup', action='store_true')
    p.add_argument('--watch', action='store_true')
    p.add_argument('--interval', type=int, default=10)
    a = p.parse_args()
    if a.setup:
        setup()
    else:
        while True:
            try:
                sync()
            except Exception as exc:
                if not a.watch:
                    raise
                print(f'Sync failed ({type(exc).__name__}); retry next cycle', flush=True)
            if not a.watch:
                break
            time.sleep(max(2,a.interval))
