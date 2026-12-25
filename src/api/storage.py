import io
import os
from contextlib import contextmanager
from .security import hash_password, seal, unseal


class Backend:
    def __init__(self):
        import psycopg2
        from minio import Minio
        self.pg = psycopg2
        self.key = bytes.fromhex(os.environ['DLP_STORAGE_KEY'])
        if len(self.key) != 32: raise ValueError('Storage key must be 256 bits')
        self.minio = Minio(os.environ.get('DLP_MINIO_ENDPOINT', '127.0.0.1:9000'), access_key=os.environ['DLP_MINIO_USER'],
                           secret_key=os.environ['DLP_MINIO_PASSWORD'], secure=False)

    @contextmanager
    def db(self):
        from psycopg2.extras import RealDictCursor
        conn = self.pg.connect(host=os.environ.get('DLP_DB_HOST', '127.0.0.1'),
                               port=int(os.environ.get('DLP_DB_PORT', '5433')), dbname='dlp', user='dlp',
                               password=os.environ['DLP_DB_PASSWORD'], connect_timeout=5)
        try:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur: yield cur
        finally: conn.close()

    def initialize(self):
        with self.db() as c:
            c.execute('''CREATE TABLE IF NOT EXISTS dlp_users (
                id integer PRIMARY KEY, username text UNIQUE NOT NULL,
                role text NOT NULL, password_hash text NOT NULL);
                CREATE TABLE IF NOT EXISTS dlp_audit (
                id uuid PRIMARY KEY, user_id integer NOT NULL REFERENCES dlp_users(id),
                action text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
                details jsonb NOT NULL);''')
            for uid, role in [(1001, 'employee'), (1002, 'contractor'), (2001, 'analyst')]:
                c.execute('SELECT id FROM dlp_users WHERE id=%s', (uid,))
                if c.fetchone() is None:
                    hashed = hash_password(os.environ[f'DLP_{role.upper()}_PASSWORD'])
                    c.execute('INSERT INTO dlp_users VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                              (uid, role, role, hashed))
        for bucket in ('dlp-quarantine', 'dlp-exports'):
            if not self.minio.bucket_exists(bucket): self.minio.make_bucket(bucket)

    def user(self, username=None, uid=None):
        with self.db() as c:
            if uid is not None: c.execute('SELECT * FROM dlp_users WHERE id=%s', (uid,))
            else: c.execute('SELECT * FROM dlp_users WHERE username=%s', (username,))
            return c.fetchone()

    def audit(self, event_id, user_id, action, details):
        from psycopg2.extras import Json
        with self.db() as c:
            c.execute('INSERT INTO dlp_audit (id,user_id,action,details) VALUES (%s,%s,%s,%s)',
                      (event_id, user_id, action, Json(details)))

    def event(self, event_id):
        with self.db() as c:
            c.execute('SELECT id::text,user_id,action,created_at,details FROM dlp_audit WHERE id=%s', (event_id,))
            return c.fetchone()

    def events(self):
        with self.db() as c:
            c.execute('SELECT id::text,user_id,action,created_at,details FROM dlp_audit ORDER BY created_at DESC LIMIT 100')
            return c.fetchall()

    def put(self, bucket, event_id, data):
        blob = seal(data, self.key, bucket + '/' + event_id)
        self.minio.put_object(bucket, event_id, io.BytesIO(blob), len(blob), content_type='application/octet-stream')

    def get(self, bucket, event_id):
        response = self.minio.get_object(bucket, event_id)
        try: return unseal(response.read(), self.key, bucket + '/' + event_id)
        finally: response.close(); response.release_conn()

    def delete(self, bucket, event_id): self.minio.remove_object(bucket, event_id)
