"""Exercise the Agent 698 receipt migration on a copy of the pinned read-only checkpoint."""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from . import ledger, missions, routine

ARCHIVE = "d00143da2c9d6c8d9113c07dbbd548b00faf2b6de3afe7c6c04ecfcf7cab0874"
SETTLEMENT = "0xbe652949c85a87be8111afeddde51f741c97d0a684578715773d4909a99a0c73"


def require(ok):
    if not ok:
        raise ValueError("Checkpoint or migration evidence mismatch")


def snapshot(path):
    with sqlite3.connect(path) as db:
        require(db.execute("PRAGMA integrity_check").fetchone() == ("ok",))
        require(db.execute("SELECT 1 FROM monitor_runs WHERE run_id='49202090285'").fetchone())
        require(db.execute("SELECT verdict,credited_glp FROM portal_proof_reviews WHERE tx_hash=?",
                           (missions.ARGUE_PROOFS[0][0],)).fetchone() == ("verified",150))
        for name, chain, tx in ((routine.TASK,4217,SETTLEMENT), ("argue-fun",8453,missions.ARGUE_PROOFS[0][0])):
            require(db.execute("SELECT mission FROM verified_transactions WHERE chain=? AND tx_hash=?",
                               (chain,tx)).fetchone() == (name,))
        tables = ("monitor_runs", "evidence", "operations", "verified_transactions",
                  "portal_proof_reviews", "covered_hours")
        return {t: db.execute("SELECT * FROM "+t+" ORDER BY rowid").fetchall() for t in tables}


def run(archive):
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == ARCHIVE)
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"copy.sqlite3"
        with ZipFile(archive) as data:
            path.write_bytes(data.read("journal.sqlite3"))
        before = snapshot(path)
        first = routine.import_history(ledger.Ledger(path))
        restored = ledger.Ledger(path)
        second = routine.import_history(restored)
        require(first == 2 and second == 0 and before == snapshot(path))
        require(not restored.unresolved() and restored.has_receipt(routine.TASK))
        return dict(input_run=49202090285, zip_sha256=ARCHIVE, original_tables_unchanged=len(before),
                    prior_runs=len(before["monitor_runs"]), verified_transactions=len(before["verified_transactions"]),
                    imported=first, imported_on_restart=second, live_writes=0, target="temporary_copy")


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), sort_keys=True))
