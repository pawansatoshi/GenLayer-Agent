"""Persistent, deduplicated evidence and fail-closed operation recovery for Agent 698."""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime

from .sources import HASH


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
                CREATE TABLE IF NOT EXISTS verified_transactions (
                  chain INTEGER NOT NULL, tx_hash TEXT NOT NULL, mission TEXT NOT NULL,
                  verified_at TEXT NOT NULL, PRIMARY KEY (chain, tx_hash)
                );
                CREATE TABLE IF NOT EXISTS monitor_runs (
                  run_id TEXT PRIMARY KEY, trigger TEXT NOT NULL, observed_at TEXT NOT NULL,
                  available INTEGER NOT NULL, read_failed INTEGER NOT NULL,
                  eligible_reports INTEGER NOT NULL, acknowledged_reports INTEGER NOT NULL,
                  prior_proof_blocks INTEGER NOT NULL, recoveries INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS portal_proof_reviews (
                  tx_hash TEXT PRIMARY KEY, verdict TEXT NOT NULL, credited_glp INTEGER,
                  checked_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS routine_receipts (
                  mission TEXT NOT NULL, identity TEXT NOT NULL, credit INTEGER NOT NULL,
                  first_seen TEXT NOT NULL, PRIMARY KEY(mission,identity)
                );
                CREATE TABLE IF NOT EXISTS provider_breaker (
                  provider TEXT PRIMARY KEY, retry_at INTEGER NOT NULL, reason TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS covered_hours (
                  nominal_hour TEXT PRIMARY KEY, run_id TEXT NOT NULL
                );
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

    def record_verified_transaction(self, mission, chain, digest):
        """Keep an independently verified public transaction attached to one mission."""
        if type(chain) is not int or chain <= 0 or not isinstance(digest, str) or not HASH.fullmatch(digest):
            raise ValueError("Invalid chain transaction identity")
        digest = digest.lower()
        with self.connection() as db:
            row = db.execute("INSERT OR IGNORE INTO verified_transactions VALUES (?,?,?,?)",
                             (chain, digest, mission, now()))
            if not row.rowcount:
                owner = db.execute("SELECT mission FROM verified_transactions WHERE chain=? AND tx_hash=?",
                                   (chain, digest)).fetchone()[0]
                if owner != mission:
                    raise Conflict("Transaction is already attributed to a different mission")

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

    def recent_proof_review(self, digest):
        with self.connection() as db:
            return db.execute('''SELECT verdict, credited_glp, checked_at FROM portal_proof_reviews WHERE tx_hash=?
                AND checked_at >= strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now',
                    CASE WHEN verdict='rejected' OR credited_glp>0 THEN '-1 day' ELSE '-45 minutes' END)''',
                              (digest,)).fetchone()

    def record_proof_review(self, digest, verdict, credit):
        checked_at = now()
        with self.connection() as db:
            db.execute('''INSERT INTO portal_proof_reviews VALUES (?,?,?,?) ON CONFLICT(tx_hash)
                DO UPDATE SET verdict=excluded.verdict, credited_glp=excluded.credited_glp, checked_at=excluded.checked_at''',
                       (digest, verdict, credit, checked_at))
        return verdict, credit, checked_at

    def record_run(self, run_id, trigger, missions, coordination_stage):
        if not isinstance(run_id, str) or not run_id.isascii() or not run_id.isdecimal() or len(run_id) > 20:
            raise ValueError("Invalid monitor run identity")
        if trigger not in {"workflow_dispatch", "schedule"}:
            raise ValueError("Unexpected monitor trigger")
        rows = list(missions.values())
        executions = [row["execution"] for row in rows if "execution" in row]
        failed_reads = sum(row["state"] == "read_failed" or row.get("portal_review") == "source_unavailable" for row in rows)
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO monitor_runs VALUES (?,?,?,?,?,?,?,?,?)", (
                run_id, trigger, now(), len(rows), failed_reads,
                len(executions), executions.count("portal_acknowledged"), sum(row.get("prior_proof") is True for row in rows),
                int(coordination_stage in {"confirmed", "expired_unused"}),
            ))
            db.execute("DELETE FROM monitor_runs WHERE observed_at < strftime('%Y-%m-%dT%H:%M:%S+00:00','now','-90 days')")

    def metrics(self):
        with self.connection() as db:
            runs = db.execute('''SELECT trigger, count(*), sum(available), sum(read_failed),
                sum(eligible_reports), sum(acknowledged_reports), sum(prior_proof_blocks), sum(recoveries)
                FROM monitor_runs GROUP BY trigger''').fetchall()
            transactions = db.execute("SELECT count(*) FROM verified_transactions").fetchone()[0]
        counters = ("runs", "mission_reads", "failed_reads", "report_checks", "acknowledged_reports", "prior_proof_blocks", "reconciled_locks")
        return {"by_trigger": {trigger: dict(zip(counters, values, strict=True)) for trigger, *values in runs},
                "verified_transactions": transactions, "window_days": 90}

    def covered_hour(self, nominal_hour):
        with self.connection() as db:
            row = db.execute("SELECT run_id FROM covered_hours WHERE nominal_hour=?", (nominal_hour,)).fetchone()
        return row[0] if row else None

    def cover_hour(self, nominal_hour, run_id):
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO covered_hours VALUES (?,?)", (nominal_hour, run_id))
            db.execute("DELETE FROM covered_hours WHERE nominal_hour < strftime('%Y-%m-%dT%H:%M:%S+00:00','now','-90 days')")

    def remember_receipt(self, mission, identity, credit):
        """Idempotent evidence, never a running account balance."""
        if type(credit) is not int or credit <= 0 or not identity:
            raise Conflict("Invalid verified credit")
        key = fingerprint([mission, str(identity)])
        with self.connection() as db:
            added = db.execute("INSERT OR IGNORE INTO routine_receipts VALUES (?,?,?,?)",
                               (mission, key, credit, now())).rowcount
            if not added and db.execute("SELECT credit FROM routine_receipts WHERE mission=? AND identity=?",
                                        (mission, key)).fetchone() != (credit,):
                raise Conflict("Conflicting credit")
            return bool(added)

    def has_receipt(self, mission):
        with self.connection() as db:
            return db.execute("SELECT 1 FROM routine_receipts WHERE mission=?", (mission,)).fetchone() is not None

    def block_provider(self, provider, until, reason):
        with self.connection() as db:
            db.execute("""INSERT INTO provider_breaker VALUES (?,?,?) ON CONFLICT(provider)
                DO UPDATE SET retry_at=excluded.retry_at,reason=excluded.reason
                WHERE excluded.retry_at > provider_breaker.retry_at""", (provider, until, reason))

    def breaker(self, provider, at):
        with self.connection() as db:
            return db.execute("SELECT reason,retry_at FROM provider_breaker WHERE provider=? AND retry_at>?",
                              (provider, at)).fetchone()
