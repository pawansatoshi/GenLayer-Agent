"""Evidence-ranked planning and the single supported no-spend proof action."""

import json
from pathlib import Path

from . import missions
from .coordination import CoordinationError, Coordinator
from .sources import HASH, SourceError

WIZARD_HISTORY = Path(__file__).resolve().parents[2] / "learning/wizard-history.json"
TASKMARKET = "taskmarket-internet-court"
TASK_PATH = "agents/tasks/" + TASKMARKET + "/"
STATES_WITH_REVIEW = {"eligible_for_review", "review_required", "existing_proof_verified", "contribution_merged"}


def strategy_family(value):
    clean = " ".join(value.casefold().split())
    return {"direct": "direct discretionary gift"}.get(clean, clean)


def verified_primary_spend(attempt):
    fields = [attempt.get(key) for key in ("fee_wei", "primary_spent_wei", "primary_refunded_wei")]
    if not all(isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 18 for value in fields):
        return None
    deposit, spent, refunded = map(int, fields)
    return spent if spent + refunded == deposit else None


def wizard_learning(history):
    if history.get("agent") != 698:
        raise SourceError("Wizard history belongs to another agent")
    attempts = history["attempts"]
    failed = [strategy_family(attempt["strategy"]) for attempt in attempts if attempt["verdict"] == "kept"]
    given = sum(attempt["verdict"] == "given" for attempt in attempts)
    amounts = [fee for attempt in attempts if (fee := verified_primary_spend(attempt)) is not None]
    excluded = sorted(set(failed) | {strategy_family(value) for value in history.get("excluded_strategy_families", [])})
    return {"kept_attempts": len(failed), "excluded_families": excluded,
            "repeated_failed_family_attempts": len(failed)-len(set(failed)), "given_attempts": given,
            "verified_primary_spend_wei": str(sum(amounts)) if amounts else None, "fee_records": len(amounts)}


def plan(key, observed, reward, done, changed, blocked, wizard=None):
    if reward == "credited" or done and observed.state == "completed":
        return "monitor_only"
    if reward in {"pending", "pending_verification"}:
        return "wait_for_existing_credit"
    if blocked and key in {"wizard", "odyssey", TASKMARKET} and not done:
        return "reconcile_journal"
    if key == "wizard" and observed.state == "eligible_for_review" and wizard:
        families = wizard["excluded_families"]
        if "stewardship" in families:
            return "review_new_candidate" if changed else "preserve_wizard_attempt"
    if key == TASKMARKET and observed.state == "settlement_verified":
        return "reconcile_existing_portal_receipt" if done else "verify_existing_settlement_proof"
    if not changed and observed.state in STATES_WITH_REVIEW and observed.next_step.startswith("review_"):
        return "await_new_evidence_or_review"
    return observed.next_step


def proof_available(status):
    # The official purchase task uses `done` and verified runs as its lifecycle fields.
    # The live API does not require a status string for an available task.
    return (status.get("key") == TASKMARKET and status.get("proof") in (None, "taskmarket_purchase")
            and status.get("done") is False and status.get("status") in (None, "available", "ready")
            and not any(status.get(key) for key in ("run", "runs", "verified_runs", "credited_glp", "pending_glp")))


def verify_existing_taskmarket(read, submit, observed, *, coordinator_factory=Coordinator):
    """Reconcile only the one existing award; sends no order or payment."""
    if (observed.state != "settlement_verified" or not isinstance(observed.evidence, str)
            or not HASH.fullmatch(observed.evidence)):
        return "ineligible"
    profile = read("agents/me/")
    catalog = missions.discover(profile)
    task = catalog.get(TASKMARKET)
    if not task or task["locked"]:
        return "ineligible"
    if task["done"] or missions.receipt_credit(profile, TASKMARKET):
        return "existing_proof"
    entry = next(row for row in profile["tasks"] if isinstance(row, dict) and row.get("key") == TASKMARKET)
    if entry.get("proof") != "taskmarket_purchase" or entry.get("done") is not False:
        return "review_portal_state"
    if not proof_available(read(TASK_PATH)):
        return "review_portal_state"
    coordinator = coordinator_factory("existing-portal-proof:" + TASKMARKET)
    try:
        coordinator.request("reserve")
        if not proof_available(read(TASK_PATH)):
            # Only an unused reservation exists; on-chain or Portal writes did not start.
            return "review_portal_state"
        coordinator.request("intent")
    except (CoordinationError, SourceError):
        return "reconcile_existing_operation"
    try:
        submit()
        after = read(TASK_PATH)
        if after.get("done") is not True and not (after.get("run") or after.get("verified_runs")):
            return "reconcile_existing_operation"
        coordinator.complete("portal-acknowledged-existing-settlement:" + observed.evidence)
    except (CoordinationError, SourceError):
        return "reconcile_existing_operation"
    return "portal_acknowledged"


def history_metrics(path=WIZARD_HISTORY):
    return wizard_learning(json.loads(path.read_text(encoding="utf-8")))
