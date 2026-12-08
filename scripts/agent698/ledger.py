"""Persistent, deduplicated evidence and fail-closed operation recovery for Agent 698."""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime


class Conflict(RuntimeError):
    """An operation or its evidence disagrees with persistent state."""


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


class Ledger:
    def __init__(self, path):
        self.path = path
        with self.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS evidence (
                  mission TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL,
                  observed_at TEXT NOT NULL, PRIMARY KEY (mission, digest)
                );
                CREATE TABLE IF NOT EXISTS operations (
                  operation TEXT PRIMARY KEY, mission TEXT NOT NULL, state TEXT NOT NULL
                    CHECK (state IN ('claimed','uncertain','confirmed','failed')),
                  evidence TEXT, updated_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS single_unresolved_operation
                  ON operations ((1)) WHERE state IN ('claimed','uncertain');
            ''')

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15, isolation_level="IMMEDIATE")
        try:
            with db:
                yield db
        finally:
            db.close()

    def observe(self, mission, state, evidence):
        """Store a content digest and fixed state. Source payloads stay out of the journal."""
        with self.connection() as db:
            result = db.execute("INSERT OR IGNORE INTO evidence VALUES (?,?,?,?)",
                                (mission, fingerprint([state, evidence]), state, now()))
            return result.rowcount == 1

    def claim(self, mission, operation_identity):
        """Claim immediately before a side effect. A crash leaves the wallet blocked."""
        operation = fingerprint([mission, operation_identity])
        with self.connection() as db:
            try:
                db.execute("INSERT INTO operations VALUES (?,?, 'claimed',NULL,?)", (operation, mission, now()))
            except sqlite3.IntegrityError as error:
                raise Conflict("Operation already recorded or another operation needs reconciliation") from error
        return operation

    def transition(self, operation, state, *, evidence=None):
        if state not in {"uncertain", "confirmed", "failed"}:
            raise ValueError("Unsupported operation outcome")
        if state != "uncertain" and not evidence:
            raise ValueError("A terminal outcome requires independent evidence")
        with self.connection() as db:
            change = db.execute('''UPDATE operations SET state=?, evidence=?, updated_at=?
                WHERE operation=? AND state IN ('claimed','uncertain')''',
                (state, fingerprint(evidence) if evidence else None, now(), operation))
            if change.rowcount != 1:
                raise Conflict("Operation already resolved or unknown")

    def unresolved(self):
        with self.connection() as db:
            return db.execute("SELECT operation, mission, state FROM operations WHERE state IN ('claimed','uncertain')").fetchall()
