"""Read-only mission discovery, reconciliation and persistent recommendations."""

import argparse
import json
import os
import sqlite3
from pathlib import Path

from . import missions, research
from .ledger import Conflict, Ledger
from .sources import SourceError, portal

PARTNERS = {"pnp-ethpq": research.status, "argue-fun": missions.argue, "taskmarket-internet-court": missions.taskmarket}


def collect(read, ledger, partners=None):
    partners = PARTNERS if partners is None else partners
    profile = read("agents/me/")
    catalog = missions.discover(profile)
    studio = {}
    if any(key in catalog and not catalog[key]["locked"] for key in ("wizard", "odyssey")):
        for key, path in (("wizard", "wizard/"), ("odyssey", "trials/")):
            try:
                studio[key] = read(path)
            except SourceError:
                studio[key] = {}
    pending = bool(ledger.unresolved())
    result = {}
    for key, flags in sorted(catalog.items()):
        try:
            if flags["locked"]:
                observed = missions.Observation("locked", "wait_for_eligibility")
            elif key not in missions.SUPPORTED:
                observed = missions.Observation("unreviewed", "review_official_requirements")
            elif key in studio:
                other = "odyssey" if key == "wizard" else "wizard"
                observed = missions.studio_observation(key, studio[key], studio[other].get("user") or {})
            else:
                observed = partners[key]()
            if key == "argue-fun" and observed.state == "existing_proof_verified":
                for transaction in observed.evidence:
                    ledger.record_verified_transaction(key, 8453, transaction)
            elif key == "taskmarket-internet-court" and observed.state == "settlement_verified":
                ledger.record_verified_transaction(key, 4217, observed.evidence)
            credit = missions.receipt_credit(profile, key)
            reward = missions.reward_state(key, observed, credit)
            changed = ledger.observe(key, observed.state, [observed.next_step, observed.evidence, credit, flags])
            next_step = observed.next_step
            if pending:
                next_step = "reconcile_journal"
            elif reward == "credited" or flags["done"] and observed.state == "completed":
                next_step = "monitor_only"
            elif reward == "pending":
                next_step = "wait_for_existing_credit"
            elif not changed and next_step.startswith("review_"):
                next_step = "await_new_evidence_or_review"
            result[key] = {"state": observed.state, "next": next_step, "reward": reward, "new_evidence": changed}
        except (Conflict, SourceError, ValueError, TypeError, KeyError):
            result[key] = {"state": "read_failed", "next": "review_source", "new_evidence": False}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("observe", "taskmarket", "argue", "ethpq-preflight"))
    parser.add_argument("--journal", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "observe":
            token = os.environ.get("GENLAYER_PORTAL_API_KEY", "").strip()
            if not token or args.journal is None:
                raise SourceError("Portal credential and persistent journal path required")
            output = collect(lambda path: portal(token, path), Ledger(args.journal))
        elif args.mode == "taskmarket":
            output = missions.taskmarket().__dict__
        elif args.mode == "argue":
            output = missions.argue().__dict__
        else:
            output = research.preflight(Path(__file__).resolve().parents[2])
        print(json.dumps(output, sort_keys=True))
    except (SourceError, sqlite3.Error, ValueError, TypeError, KeyError, OSError) as exc:
        raise SystemExit(f"Mission read failed ({type(exc).__name__})") from None


if __name__ == "__main__":
    main()
