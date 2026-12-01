"""Idempotent SQLite schema bootstrap for the dedup registry (DEDUP-01).

ensure_schema() creates the prospect, email_events, free_email_domains, and
template_override tables (if they don't already exist), seeds the
free-email-domain exclusion list, and can be called on every app boot
without raising on a pre-existing database file. It also applies additive
column migrations to an existing prospect table (opening_line, first_name,
draft_source for D-04 draft persistence; title and last_name for Phase 4 —
title backs QUEUE-02's role column in the Review Queue, last_name backs
Phase 4's Apollo contact-creation payload), keeping the idempotent-boot
guarantee intact.
"""
from __future__ import annotations

import os
import sqlite3

DDL = """
CREATE TABLE IF NOT EXISTS prospect (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT NOT NULL,
    company             TEXT,
    company_domain      TEXT,               -- lowercased registrable domain, e.g. "acme.com"
    apollo_person_id    TEXT,                -- id from mixed_people/api_search (pre-enrichment)
    apollo_contact_id   TEXT,                -- id from /contacts, set only once converted
    email               TEXT,
    path                TEXT,                -- 'club_sponsorship' | 'productthon' | 'client_sourcing'
    status              TEXT NOT NULL DEFAULT 'found'
                        CHECK (status IN (
                            'found','selected','enriched',
                            'contact_created','drafted','approved','sequenced'
                        )),
    sequence_id         TEXT,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS email_events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    prospect_id         INTEGER NOT NULL REFERENCES prospect(id),
    apollo_contact_id   TEXT,
    event_type          TEXT NOT NULL,       -- 'sent' | 'opened' | 'replied' | 'bounced' | 'unsubscribed'
    occurred_at         TIMESTAMP,
    raw_payload         TEXT,                -- JSON blob; Apollo stats schema is under-documented -
                                              -- store raw response for forward-compat
    polled_at           TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS free_email_domains (
    domain TEXT PRIMARY KEY
);
INSERT OR IGNORE INTO free_email_domains (domain) VALUES
    ('gmail.com'), ('outlook.com'), ('yahoo.com'), ('hotmail.com'), ('icloud.com');

-- Per-path shared email template overrides (D-05). path is one of
-- 'club_sponsorship' | 'productthon' | 'client_sourcing' (same three slugs
-- as prospect.path / discovery/logic.py's PATH_CONFIG). This is a brand-new
-- table -- CREATE TABLE IF NOT EXISTS alone is idempotent, so it is NOT
-- added to _NEW_COLUMNS/_migrate_columns (that mechanism is for ALTER TABLE
-- additions onto the already-populated prospect table only).
CREATE TABLE IF NOT EXISTS template_override (
    path        TEXT PRIMARY KEY,
    subject     TEXT NOT NULL,
    body        TEXT NOT NULL,
    updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

# Views must be dropped and recreated explicitly on every boot — SQLite's
# CREATE VIEW IF NOT EXISTS support is inconsistent for views over schema
# objects that may evolve (RESEARCH.md Pitfall 3).
VIEW_DDL = """
DROP VIEW IF EXISTS contacted_registry;
CREATE VIEW contacted_registry AS
SELECT
    p.id,
    p.apollo_person_id,
    p.apollo_contact_id,
    p.company_domain,
    CASE
        WHEN p.company_domain IS NULL THEN NULL
        WHEN p.company_domain IN (SELECT domain FROM free_email_domains) THEN NULL
        ELSE p.company_domain
    END AS dedupable_domain,   -- NULL means "don't use for domain-level dedup"
    p.status
FROM prospect p
WHERE p.apollo_contact_id IS NOT NULL;   -- only rows that reached "contact_created" or later
"""

# Additive column migration for D-04 draft persistence. CREATE TABLE IF NOT
# EXISTS above is a no-op against an already-populated prospect table, so
# these columns must be added retroactively via ALTER TABLE (RESEARCH.md
# Pitfall 1). Column names/types are hardcoded here only — never interpolate
# a caller-supplied or Apollo-derived value into DDL.
_NEW_COLUMNS = [
    ("opening_line", "TEXT"),
    ("first_name", "TEXT"),
    ("draft_source", "TEXT"),  # 'ai' | 'fallback'
    ("title", "TEXT"),         # Apollo match title -- backs QUEUE-02's role column
    ("last_name", "TEXT"),     # backs Phase 4's Apollo contact-creation payload
    ("in_queue", "INTEGER NOT NULL DEFAULT 1"),  # 0 = saved, but hidden from Review Queue
]


def _migrate_columns(conn: sqlite3.Connection) -> None:
    """Add any missing prospect columns from _NEW_COLUMNS, idempotently.

    Each ALTER TABLE is wrapped so the already-exists OperationalError (the
    column was added on a prior boot) is swallowed; any other error is
    re-raised.
    """
    for name, coltype in _NEW_COLUMNS:
        try:
            conn.execute(f"ALTER TABLE prospect ADD COLUMN {name} {coltype}")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e):
                raise


def _archive_older_draft_batches(conn: sqlite3.Connection) -> None:
    """Hide drafted contacts older than the latest batch for their path.

    The latest batch is every draft created within two minutes of that
    path's newest draft. Older drafts stay stored so search will not offer
    those people again. Safe to run on every boot.
    """
    conn.execute(
        """
        UPDATE prospect
        SET in_queue = 0
        WHERE status = 'drafted'
          AND in_queue = 1
          AND created_at < datetime(
                (SELECT MAX(p2.created_at) FROM prospect p2
                 WHERE p2.path = prospect.path AND p2.status = 'drafted'),
                '-2 minutes')
        """
    )


POSTGRES_DDL = """
CREATE TABLE IF NOT EXISTS prospect (
    id                  BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    name                TEXT NOT NULL,
    company             TEXT,
    company_domain      TEXT,
    apollo_person_id    TEXT,
    apollo_contact_id   TEXT,
    email               TEXT,
    path                TEXT,
    status              TEXT NOT NULL DEFAULT 'found'
                        CHECK (status IN (
                            'found','selected','enriched',
                            'contact_created','drafted','approved','sequenced'
                        )),
    sequence_id         TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    opening_line        TEXT,
    first_name          TEXT,
    draft_source        TEXT,
    title               TEXT,
    last_name           TEXT,
    in_queue            INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS email_events (
    id                  BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    prospect_id         BIGINT NOT NULL REFERENCES prospect(id),
    apollo_contact_id   TEXT,
    event_type          TEXT NOT NULL,
    occurred_at         TIMESTAMPTZ,
    raw_payload         TEXT,
    polled_at           TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS free_email_domains (
    domain TEXT PRIMARY KEY
);

INSERT INTO free_email_domains (domain) VALUES
    ('gmail.com'), ('outlook.com'), ('yahoo.com'), ('hotmail.com'), ('icloud.com')
ON CONFLICT (domain) DO NOTHING;

CREATE TABLE IF NOT EXISTS template_override (
    path        TEXT PRIMARY KEY,
    subject     TEXT NOT NULL,
    body        TEXT NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

_COPY_TABLES = ("prospect", "email_events", "template_override")


def _execute_postgres_script(conn, script: str) -> None:
    for statement in script.split(";"):
        statement = statement.strip()
        if statement:
            conn.execute(statement)


def _archive_older_draft_batches_postgres(conn) -> None:
    conn.execute(
        """
        UPDATE prospect
        SET in_queue = 0
        WHERE status = 'drafted'
          AND in_queue = 1
          AND created_at < (
                SELECT MAX(p2.created_at) FROM prospect p2
                WHERE p2.path = prospect.path AND p2.status = 'drafted'
              ) - interval '2 minutes'
        """
    )


def _copy_local_rows_if_remote_empty(conn) -> None:
    """Copy this computer's contact file once, when Supabase has no contacts yet."""
    local_path = "db/outreach.db"
    if not os.path.exists(local_path):
        return
    remote_count = conn.cursor().execute("SELECT COUNT(*) FROM prospect").fetchone()[0]
    if remote_count:
        return

    local = sqlite3.connect(local_path)
    try:
        for table in _COPY_TABLES:
            columns = [
                row[1]
                for row in local.execute(f"PRAGMA table_info({table})").fetchall()
            ]
            rows = local.execute(f"SELECT {', '.join(columns)} FROM {table}").fetchall()
            if not rows:
                continue
            placeholders = ", ".join(["?"] * len(columns))
            column_list = ", ".join(columns)
            for row in rows:
                conn.execute(
                    f"INSERT INTO {table} ({column_list}) VALUES ({placeholders})",
                    tuple(row),
                )
            if "id" in columns:
                conn.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                    f"GREATEST((SELECT COALESCE(MAX(id), 1) FROM {table}), 1))"
                )
    finally:
        local.close()


def _ensure_postgres() -> None:
    from db.connect import connect

    conn = connect()
    try:
        _execute_postgres_script(conn, POSTGRES_DDL)
        _execute_postgres_script(conn, VIEW_DDL)
        _copy_local_rows_if_remote_empty(conn)
        _archive_older_draft_batches_postgres(conn)
        conn.commit()
    finally:
        conn.close()


def ensure_schema(db_path: str = "db/outreach.db") -> None:
    """Create the dedup registry schema if it does not already exist.

    Idempotent: safe to call on every app boot. The default database is
    Supabase when SUPABASE_DB_URL is set, and a local SQLite file otherwise.
    An explicit db_path always stays on SQLite so tests keep their own files.
    """
    from db.connect import uses_supabase

    if uses_supabase(db_path):
        _ensure_postgres()
        return

    parent_dir = os.path.dirname(db_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(DDL)
        conn.executescript(VIEW_DDL)
        _migrate_columns(conn)
        _archive_older_draft_batches(conn)
        conn.commit()
    finally:
        conn.close()
