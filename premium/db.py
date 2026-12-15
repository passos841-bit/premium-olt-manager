"""Small transactional storage adapter. Postgres in deployment, SQLite offline."""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import threading
import uuid
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path


class DatabaseError(RuntimeError):
    """Deliberately omit credentials, query text and row data from exceptions."""


class Conflict(ValueError):
    """Operation rejected because the stored state has changed."""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def safe_detail(text: str) -> str:
    # Callers pass a terse summary, never request bodies, terminal I/O or secrets.
    if re.search(r"password|senha|passphrase|secret|bearer|token|://|private.key", text, re.I):
        return "[protegido]"
    return " ".join(text.split())[:320]


class Transaction:
    def __init__(self, connection, postgres):
        self.connection = connection
        self.postgres = postgres

    def execute(self, query, *values):
        # SQL in this package uses '?' exclusively as a value placeholder.
        if self.postgres:
            query = query.replace("?", "%s")
        return self.connection.execute(query, values)

    def one(self, query, *values):
        row = self.execute(query, *values).fetchone()
        return dict(row) if row is not None else None

    def all(self, query, *values):
        return [dict(r) for r in self.execute(query, *values)]

    def lock(self, name):
        # SQLite write transactions already hold BEGIN IMMEDIATE.
        if self.postgres:
            self.execute("SELECT pg_advisory_xact_lock(hashtext(?))", "premium:" + name)

    def audit(self, actor, action, detail=""):
        self.execute(
            "INSERT INTO audit(event_id,at,actor,action,detail) VALUES(?,?,?,?,?)",
            uuid.uuid4().hex, now_iso(), actor[:64], action[:80], safe_detail(detail),
        )


class Database:
    def __init__(self, url):
        self.url = os.fspath(url)
        self.postgres = self.url.startswith(("postgresql://", "postgres://"))
        self.memory = self.url == ":memory:"
        self._memory_lock = threading.RLock()
        self._memory_db = None
        if self.url.startswith("sqlite:///"):
            self.url = self.url[len("sqlite:///"):]
            self.memory = self.url == ":memory:"
        if not self.postgres and ("://" in self.url or not self.url):
            raise ValueError("URL de banco de dados inválida.")

    def _connect_sqlite(self):
        if self.memory and self._memory_db is not None:
            return self._memory_db
        conn = sqlite3.connect(self.url, isolation_level=None, timeout=10,
                               check_same_thread=not self.memory)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        if self.memory:
            self._memory_db = conn
        return conn

    @contextmanager
    def transaction(self, write=False):
        errors = (sqlite3.Error,)
        with self._memory_lock if self.memory else nullcontext():
            try:
                if self.postgres:
                    import psycopg
                    from psycopg.rows import dict_row
                    errors = (psycopg.Error,)
                    conn = psycopg.connect(self.url, row_factory=dict_row, connect_timeout=5)
                else:
                    conn = self._connect_sqlite()
                try:
                    if self.postgres:
                        if not write:
                            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                        conn.execute("SET LOCAL lock_timeout='10s'")
                    else:
                        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                    yield Transaction(conn, self.postgres)
                    conn.commit()
                except BaseException:
                    conn.rollback()
                    raise
                finally:
                    if not self.memory:
                        conn.close()
            except errors:
                raise DatabaseError("Falha na transação do banco de dados.") from None

    def init(self):
        if not (self.postgres or self.memory):
            path = Path(self.url)
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            try:
                if not path.is_file():
                    raise DatabaseError("Arquivo de banco inválido.")
                os.fchmod(fd, 0o600)
            finally:
                os.close(fd)
        with self.transaction(write=True) as tx:
            tx.lock("schema")
            tx.execute("CREATE TABLE IF NOT EXISTS schema_changes"
                       "(version TEXT PRIMARY KEY, checksum TEXT NOT NULL)")
            applied = {r["version"]: r["checksum"] for r in tx.all("SELECT * FROM schema_changes")}
            files = sorted(Path(__file__).with_name("migrations").glob("*.sql"))
            if not files or list(sorted(applied)) != [f.name for f in files[:len(applied)]]:
                raise DatabaseError("Sequência de migrações incompatível.")
            for file in files:
                sql = file.read_text(encoding="utf-8")
                checksum = hashlib.sha256(sql.encode()).hexdigest()
                if file.name in applied:
                    if applied[file.name] != checksum:
                        raise DatabaseError("Migração já aplicada foi modificada.")
                    continue
                # Migrations contain simple DDL only, no embedded semicolons.
                for statement in sql.split(";"):
                    if statement.strip():
                        tx.execute(statement)
                tx.execute("INSERT INTO schema_changes(version,checksum) VALUES(?,?)",
                           file.name, checksum)

    def audit(self, actor, action, detail=""):
        with self.transaction(write=True) as tx:
            tx.audit(actor, action, detail)

    def audits(self, limit=200):
        with self.transaction() as tx:
            return tx.all("SELECT at,actor,action,detail FROM audit ORDER BY at DESC LIMIT ?",
                          max(1, min(int(limit), 1000)))
