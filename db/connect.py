"""Open the shared contact database.

The default path uses Supabase when SUPABASE_DB_URL is set, so every laptop
with that secret shares one list. Tests pass a temporary file path and stay
on SQLite. The database password is never logged.
"""
from __future__ import annotations

import sqlite3
import tomllib
from pathlib import Path

DEFAULT_DB_PATH = "db/outreach.db"


def uses_supabase(db_path: str = DEFAULT_DB_PATH) -> bool:
    return db_path == DEFAULT_DB_PATH and bool(_supabase_url())


def connect(db_path: str = DEFAULT_DB_PATH):
    if uses_supabase(db_path):
        import psycopg

        return _PostgresConnection(psycopg.connect(_supabase_url(), connect_timeout=20))
    return sqlite3.connect(db_path)


def _supabase_url() -> str | None:
    try:
        import streamlit as st

        url = st.secrets.get("SUPABASE_DB_URL")
        if url:
            return str(url).strip()
    except Exception:
        pass
    secrets_path = Path(".streamlit/secrets.toml")
    if not secrets_path.exists():
        return None
    try:
        data = tomllib.loads(secrets_path.read_text())
    except tomllib.TOMLDecodeError:
        return None
    url = data.get("SUPABASE_DB_URL")
    return str(url).strip() if url else None


def _placeholders(sql: str) -> str:
    return sql.replace("?", "%s")


class _PostgresCursor:
    def __init__(self, cursor):
        self._cursor = cursor

    def execute(self, sql: str, params=()):
        self._cursor.execute(_placeholders(sql), params or None)
        return self

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    @property
    def description(self):
        return self._cursor.description


class _PostgresConnection:
    def __init__(self, connection):
        self._connection = connection

    def execute(self, sql: str, params=()):
        self._connection.execute(_placeholders(sql), params or None)
        return self

    def cursor(self):
        return _PostgresCursor(self._connection.cursor())

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()
