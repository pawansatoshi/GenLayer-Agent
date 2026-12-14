"""Mission discovery, evidence-based plans and the allowlisted no-spend proof action."""

import argparse
import json
import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

from . import missions, planner, research, routine
from .coordination import CoordinationError, Coordinator
from .ledger import Conflict, Ledger
from .schedule import scheduled_hour
from .sources import SourceError, portal, submit_existing_taskmarket

PARTNERS = {"pnp-ethpq": research.status, "argue-fun": missions.argue, "taskmarket-internet-court": missions.taskmarket}
RECONCILED_STAGES = routine.CLEAR


def collect(read, ledger, partners=None, *, coordinator=None, submit=None, metrics=None, profile=None,
            coordinator_factory=Coordinator):
    partners = PARTNERS if partners is None else partners
    profile = read("agents/me/") if profile is None else profile
    catalog = missions.discover(profile)
    studio = {}
    if any(key in catalog and not catalog[key]["locked"] for key in ("wizard", "odyssey")):
        for key, path in (("wizard", "wizard/"), ("odyssey", "trials/")):
            try:
                studio[key] = read(path)
            except SourceError:
                studio[key] = {}
    pending = bool(ledger.unresolved()) or bool(coordinator and coordinator.get("stage") not in RECONCILED_STAGES)
    settlement = None
    result = {}
    for key, flags in sorted(catalog.items()):
        prior_proof = key == planner.TASKMARKET and flags["done"]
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
                settlement = observed
            credit = missions.receipt_credit(profile, key)
            reward = missions.reward_state(key, observed, credit)
            if key == planner.TASKMARKET and reward in {"credited", "pending"}:
                prior_proof = True
            evidence = [observed.next_step, observed.evidence, credit, flags]
            review = missions.argue_portal_review(read, ledger, observed) if key == "argue-fun" and reward != "credited" else None
            if review:
                verdict, confirmed_glp, checked_at = review
                evidence.append((verdict, confirmed_glp))
                if confirmed_glp is not None:
                    reward = "credited"
                elif verdict == "pending" and reward == "unverified":
                    reward = "pending_verification"
            changed = ledger.observe(key, observed.state, evidence)
            next_step = planner.plan(key, observed, reward, flags["done"], changed, pending, wizard=metrics)
            if key == "pnp-ethpq" and credit and reward == "unverified":
                next_step = "monitor_only"
            result[key] = {"state": observed.state, "next": next_step, "reward": reward, "new_evidence": changed}
            if reward == "credited":
                imported = routine.sync_receipts(ledger, key, credit)
                if review and confirmed_glp == 150:
                    imported += ledger.remember_receipt(key, missions.ARGUE_PROOFS[0][0], confirmed_glp)
                result[key]["verified_receipts_added"] = imported
            if observed.state == "contract_review_required":
                result[key]["eligibility"] = observed.evidence
            if review:
                result[key]["portal_review"] = verdict
                if checked_at is not None:
                    result[key]["portal_review_checked_at"] = checked_at
                if confirmed_glp is not None:
                    result[key]["credited_glp"] = confirmed_glp
            result[key]["classification"] = routine.classify(key, flags, result[key], studio, pending)
            if key == "wizard":
                result[key]["next"] = {
                    "owner_controlled": "owner_review_only",
                    "awaiting_verification": "reconcile_existing_attempt",
                }.get(result[key]["classification"], "check_account_and_bounty")
        except (Conflict, SourceError, ValueError, TypeError, KeyError, AttributeError):
            result[key] = {"state": "read_failed", "next": "review_source", "new_evidence": False, "classification": "blocked"}
        if prior_proof or result[key].get("execution") == "existing_proof":
            result[key]["prior_proof"] = True
    if coordinator is not None:
        routine.finish(read, ledger, result, settlement, coordinator.get("stage"), submit,
                       coordinator_factory)
    return result


def observe_run(read, journal_path, slot, can_reconcile, submit=None, *,
                ledger_factory=Ledger, coordinator_factory=Coordinator):
    # Check identity before opening local state or invoking a coordinator action.
    profile = read("agents/me/")
    missions.discover(profile)
    journal = ledger_factory(journal_path)
    previous_run = journal.covered_hour(slot) if slot else None
    if previous_run:
        return journal, {"_coverage": "already_covered", "hour": slot, "verified_run": previous_run}, None, None
    try:
        coordinator = coordinator_factory().request("reconcile" if can_reconcile else "inspect")
    except CoordinationError:
        coordinator = {"stage": "unavailable"}
    stage = coordinator.get("stage")
    metrics = planner.history_metrics()
    supported_submit = submit if can_reconcile and stage in RECONCILED_STAGES else None
    output = collect(read, journal, coordinator=coordinator, submit=supported_submit, metrics=metrics, profile=profile,
                     coordinator_factory=coordinator_factory)
    return journal, output, stage, metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("observe", "taskmarket", "argue", "ethpq-preflight"))
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--execute-reviewed-free", action="store_true")
    parser.add_argument("--cron")
    parser.add_argument("--scheduled-at")
    args = parser.parse_args()
    try:
        if args.mode == "observe":
            token = os.environ.get("GENLAYER_PORTAL_API_KEY", "").strip()
            if not token or args.journal is None:
                raise SourceError("Portal credential and persistent journal path required")
            trigger = os.environ.get("GITHUB_EVENT_NAME")
            slot = scheduled_hour(args.cron, args.scheduled_at) if trigger == "schedule" else None
            can_reconcile = trigger == "schedule" and slot is not None and args.execute_reviewed_free
            budget = routine.PortalBudget(Ledger(args.journal))
            enabled = can_reconcile and routine.scheduled_write(os.environ, slot, datetime.now(timezone.utc))
            journal, output, stage, metrics = observe_run(
                lambda path: budget.call(portal, token, path), args.journal, slot, can_reconcile,
                (lambda: budget.call(submit_existing_taskmarket, token, write=True)) if enabled else None,
                coordinator_factory=Coordinator)
            if output.get("_coverage") == "already_covered":
                print(json.dumps(output))
                return
            covered = bool(output) and not journal.unresolved() and stage in RECONCILED_STAGES and all(
                row["state"] != "read_failed" and row["next"] != "reconcile_journal"
                and row.get("portal_review") != "source_unavailable"
                and row.get("execution") != "reconcile_existing_operation" for row in output.values()
            )
            if os.environ.get("GITHUB_ACTIONS") == "true":
                run_id = os.environ.get("GITHUB_RUN_ID")
                journal.record_run(run_id, trigger, output, stage)
                if slot and covered:
                    journal.cover_hour(slot, run_id)
            output["_routine"] = {"mode": "existing-proof" if enabled else "observe",
                                  "portal_post_attempted": budget.sent, "portal_calls": budget.requests,
                                  "unresolved": bool(journal.unresolved()), "wizard": "owner_only"}
            output["_metrics"] = journal.metrics()
            output["_learning"] = {**metrics, "repeated_observations": sum(row.get("new_evidence") is False and row.get("state") != "read_failed" for row in output.values()),
                                   "coordination_stage": stage}
            if trigger == "schedule":
                output["_coverage"] = "verified" if slot and covered else "incomplete" if slot else "unattributable"
                output["hour"] = slot
                if slot and not covered:
                    print(json.dumps(output, sort_keys=True))
                    raise SystemExit("Scheduled mission reconciliation incomplete")
        elif args.mode == "taskmarket":
            output = missions.taskmarket().__dict__
        elif args.mode == "argue":
            output = missions.argue().__dict__
        else:
            output = research.preflight(Path(__file__).resolve().parents[2])
        print(json.dumps(output, sort_keys=True))
    except SourceError as exc:
        if args.mode == "observe":
            stop = budget.ledger.breaker("portal", int(budget.clock())) if "budget" in locals() else None
            print(json.dumps({"_coverage": "incomplete", "reason": stop[0] if stop else "source_unavailable",
                              "retry_no_earlier_than": stop[1] if stop else None}))
        raise SystemExit(f"Mission read failed ({exc})") from None
    except (Conflict, sqlite3.Error, ValueError, TypeError, KeyError, AttributeError, OSError) as exc:
        raise SystemExit(f"Mission read failed ({type(exc).__name__})") from None


if __name__ == "__main__":
    main()
