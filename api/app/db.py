"""PostgreSQL connection helpers for the Flowday event contract."""
import os
import psycopg
from psycopg.rows import dict_row

URL = os.getenv('DATABASE_URL', 'postgresql://calendar:calendar@db:5432/calendar')


def raw_connect():
    return psycopg.connect(URL, row_factory=dict_row, options="-c timezone=Asia/Seoul")


def connect():
    from app.workspaces import identity
    from psycopg import sql
    conn = raw_connect()
    context = identity.get()
    if context and context.get('schema_name'):
        conn.execute(sql.SQL('SET search_path TO {}').format(sql.Identifier(context['schema_name'])))
    return conn


def initialize():
    with raw_connect() as conn:
        initialize_tables(conn)
    from app.workspaces import initialize_registry
    initialize_registry()
    from psycopg import sql
    with raw_connect() as conn:
        rows = conn.execute('SELECT schema_name FROM public.workspaces').fetchall()
        for row in rows:
            conn.execute(sql.SQL('SET LOCAL search_path TO {}').format(sql.Identifier(row['schema_name'])))
            initialize_tables(conn)


def initialize_tables(conn):
        conn.execute('''
          CREATE TABLE IF NOT EXISTS events (
            event_id BIGSERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            start_at TIMESTAMPTZ NOT NULL,
            end_at TIMESTAMPTZ NOT NULL,
            source TEXT NOT NULL DEFAULT 'manual',
            memo TEXT NOT NULL DEFAULT '',
            done BOOLEAN NOT NULL DEFAULT FALSE,
            google_event_id TEXT
          )
        ''')
        conn.execute('''
          ALTER TABLE events
          ADD COLUMN IF NOT EXISTS google_event_id TEXT
        ''')
        conn.execute('''
          CREATE TABLE IF NOT EXISTS proposals (
            proposal_id BIGSERIAL PRIMARY KEY,
            title TEXT NOT NULL, start_at TIMESTAMPTZ NOT NULL,
            end_at TIMESTAMPTZ NOT NULL, source TEXT NOT NULL,
            original_text TEXT NOT NULL DEFAULT '',
            external_id TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'pending',
            event_id BIGINT REFERENCES events(event_id) ON DELETE SET NULL
          )
        ''')
        conn.execute('''
          CREATE TABLE IF NOT EXISTS google_credentials (
            id INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),
            email TEXT NOT NULL DEFAULT '',
            access_token TEXT NOT NULL,
            refresh_token TEXT NOT NULL DEFAULT '',
            scopes TEXT NOT NULL DEFAULT '',
            expiry TIMESTAMPTZ,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
          )
        ''')
        conn.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS creator_name TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS creator_color TEXT NOT NULL DEFAULT '#7357db'")
        conn.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ")
        conn.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS google_etag TEXT")
        conn.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS sync_fingerprint TEXT")
        conn.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS all_day BOOLEAN NOT NULL DEFAULT FALSE")
        conn.execute("ALTER TABLE google_credentials ADD COLUMN IF NOT EXISTS sync_token TEXT")
        conn.execute("CREATE TABLE IF NOT EXISTS google_binding (id INTEGER PRIMARY KEY CHECK(id=1),email TEXT NOT NULL)")
        conn.execute("INSERT INTO google_binding(id,email) SELECT 1,email FROM google_credentials WHERE id=1 ON CONFLICT(id) DO NOTHING")
