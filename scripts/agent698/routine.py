"""Agent 698. One bounded scheduler tick, one existing proof transport, no signer."""
import re
import time
from datetime import datetime

from . import account_audit, missions, planner
from .coordination import CoordinationError, Coordinator
from .ledger import Conflict, fingerprint
from .sources import HASH, PORTAL, SourceError

TASK = planner.TASKMARKET
DETAIL = planner.TASK_PATH
OPERATION = "existing-portal-proof:" + TASK
CLEAR = {"idle", "confirmed", "expired_unused"}

# Evidence recorded before this journal migration. A short recent-receipt
# window cannot turn an already fulfilled one-time task into a new opportunity.
# Sources: actions/runs/48152631969 and actions/runs/49187804334/job/151315551626.
HISTORY = ((TASK, "507", 300), ("argue-fun", missions.ARGUE_PROOFS[0][0], 150))


def scheduled_write(env, slot, now):
    """An explicit opt-in, only on the original scheduled main job."""
    if not slot:
        return False
    age = (now - datetime.fromisoformat(slot)).total_seconds()
    return (0 <= age < 75*60 and env.get("GITHUB_EVENT_NAME") == "schedule"
            and env.get("GITHUB_REPOSITORY") == "pawansatoshi/GenLayer-Agent"
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_RUN_ATTEMPT") == "1"
            and env.get("AGENT698_ROUTINE_MODE") == "existing-proof")


class PortalBudget:
    """Serial execution. Advertised delays survive the fallback cron and process restart."""

    def __init__(self, ledger, clock=time.time):
        self.ledger = ledger
        self.clock = clock
        self.started = time.monotonic()
        self.requests = 0
        self.sent = False

    def stop(self, status, delay=None):
        reason = {401: "unauthorized", 403: "forbidden", 429: "rate_limited",
                  409: "in_flight"}.get(status, "provider_unavailable")
        floor = 3600 if status in (401, 403, 429) else 300
        if type(delay) is not int or delay < 0:
            delay = 0 if delay is None else 2**53
        self.ledger.block_provider("portal", int(self.clock()) + max(floor, min(2**53, delay)) + 1, reason)
        raise SourceError(reason)

    def call(self, action, *args, write=False):
        if (self.ledger.breaker("portal", int(self.clock())) or self.requests >= 16
                or time.monotonic() - self.started > 360 or (write and self.sent)):
            raise SourceError("Portal circuit open")
        self.requests += 1
        self.sent |= write
        try:
            data = action(*args)
        except SourceError as error:
            self.stop(error.status, error.retry_after)
        if not isinstance(data, dict):
            self.stop(None)
        if "retry_after" in data and data["retry_after"] != 0:
            self.stop(429, data["retry_after"])
        if data.get("code") in ("attempt_in_flight", "checked_recently", "try_again", "limit_reached"):
            self.stop(409 if data["code"] == "attempt_in_flight" else 429)
        return data


def account_quota(user):
    """Do not promote a user-reported or agent-scoped counter to verified account scope."""
    left = user.get("attempts_left_today")
    if user.get("quota_scope") != "account" or type(left) is not int or left < 0:
        return None
    return left


def linked(profile):
    agent = profile.get("agent") or {}
    flags = [obj["linked"] for obj in (agent, profile) if "linked" in obj]
    return (bool(flags) and all(v is True for v in flags)
            and all(obj.get("rewards_held", False) is False for obj in (agent, profile)))


def classify(key, flags, row, studio, pending):
    if flags["locked"] or row["state"] in {"locked", "read_failed", "unreviewed"}:
        return "blocked"
    if row["reward"] in {"pending", "pending_verification"} or row["state"] == "in_flight":
        return "awaiting_verification"
    if key == "wizard":
        audit = account_audit.wizard_audit(studio["wizard"], studio["odyssey"])
        remaining = account_quota(studio["wizard"]["user"])
        row["eligibility"] = {**row.get("eligibility", {}), **audit, "account_remaining": remaining}
        if audit["state"] == "completed":
            # A participation receipt can predate a later bounty. Only the
            # owner reconciliation path binds a receipt to an exact move.
            row["bounty_credit"] = "requires_attempt_receipt"
            return "awaiting_verification"
        if not audit["review_allowed"] or pending or not remaining:
            return "blocked"
        return "owner_controlled"
    if row["reward"] == "credited" or row["state"] == "completed":
        return "complete"
    if flags["done"] or row["state"] in {"awaiting_finality", "existing_proof_verified"}:
        return "awaiting_verification"
    if key == TASK:
        return "blocked"  # promoted only after the last live checks
    if key == "pnp-ethpq" or key == "odyssey" and row["state"] == "eligible_for_review":
        return "owner_controlled"
    return "blocked"


def checked_catalog(profile):
    catalog = missions.discover(profile)
    if (not linked(profile) or not isinstance(profile.get("tasks"), list)
            or not isinstance(profile.get("locked_tasks"), list)
            or len(catalog) != len(profile["tasks"]) + len(profile["locked_tasks"])
            or not isinstance(profile.get("receipts"), list)
            or not all(isinstance(r, dict) for r in profile["receipts"])):
        raise SourceError("Unverified account or catalog")
    return catalog


def available(profile, detail):
    catalog = checked_catalog(profile)
    if (catalog.get(TASK) != {"locked": False, "done": False}
            or missions.receipt_credit(profile, TASK)
            or any(str(r.get("attempt_id")) == "507" for r in profile["receipts"])
            or any(profile.get(k) for k in ("retry_after", "current_attempt", "pending_operation"))):
        return False
    entry = next(t for t in profile["tasks"] if t["key"] == TASK)
    endpoint = "POST " + PORTAL + DETAIL + "runs/"
    steps = entry.get("steps")
    if (not isinstance(steps, list) or not any(isinstance(s, str) and
            s.split()[:2] == endpoint.split() for s in steps)):
        return False
    for obj in (entry, detail):
        if (not planner.proof_available(obj) or obj.get("proof") != "taskmarket_purchase"
                or type(obj.get("reward_glp")) is not int or obj["reward_glp"] != 300 or obj.get("locked", False) is not False
                or obj.get("is_active", True) is not True or obj.get("closed", False) is not False
                or obj.get("current_attempt") is not None or obj.get("retry_after")
                or obj.get("pending") or obj.get("limit_reached") or obj.get("active", True) is not True
                or obj.get("eligible", True) is not True or obj.get("error") or obj.get("code")
                or obj.get("receipt_id") is not None or obj.get("receipt") is not None
                or obj.get("cost", 0) != 0 or obj.get("fee", 0) != 0):
            return False
    # The shared reports limit is distinct from the Wizard play limit.
    # Without an explicit account allowance there is no unattended POST.
    return (detail.get("quota_scope") == "account" and type(detail.get("remaining")) is int
            and 0 < detail["remaining"] <= 30 and type(detail.get("verified_runs")) is int
            and detail["verified_runs"] == 0)


def matching_credit(detail, digest):
    """Never acknowledge done alone, an unrelated run, or an ambiguous result."""
    run = detail.get("run")
    if (detail.get("key") != TASK or detail.get("proof") != "taskmarket_purchase"
            or detail.get("done") is not True or not isinstance(run, dict)
            or run.get("status") != "verified" or run.get("pending_glp") != 0
            or type(run.get("pending_glp")) is not int or type(run.get("credited_glp")) is not int
            or run["credited_glp"] != 300):
        return None
    identifier = run.get("receipt_id", run.get("id"))
    if type(identifier) not in (str, int) or not re.fullmatch(r"[1-9][0-9]{0,19}", str(identifier)):
        return None
    identities = [run[k] for k in ("tx_hash", "transaction_hash", "settlement_tx_hash") if k in run]
    if (not identities or not HASH.fullmatch(digest)
            or any(not isinstance(v, str) or v.lower() != digest for v in identities)):
        return None
    return str(identifier)


def verify_existing(read, ledger, observed, submit, stage, *, factory=Coordinator):
    """The durable operation is bound to the independently verified order and transfer."""
    tx = observed.evidence
    if observed.state != "settlement_verified" or not isinstance(tx, str) or not HASH.fullmatch(tx):
        return "blocked"
    tx = tx.lower()
    identity = [missions.TASK_ID, tx]
    operation = fingerprint([TASK, identity])
    pending = ledger.unresolved()
    if pending:
        if len(pending) != 1 or pending[0][:2] != (operation, TASK):
            return "reconcile_existing_operation"
        checked_catalog(read("agents/me/"))
        receipt = matching_credit(read(DETAIL), tx)
        if receipt and stage in CLEAR:
            ledger.remember_receipt(TASK, receipt, 300)
            ledger.transition(operation, "confirmed", evidence=[tx, receipt])
            return "reconciled"
        return "reconcile_existing_operation"
    if stage not in CLEAR or ledger.has_receipt(TASK):
        return "blocked"

    def fresh():
        profile = read("agents/me/")
        checked_catalog(profile)
        return available(profile, read(DETAIL))

    if not fresh():
        return "blocked"
    if submit is None:
        return "eligible_routine"
    lock = factory(OPERATION)
    claimed = False
    try:
        if lock.request("reserve").get("stage") != "reserved" or not fresh():
            return "reservation_only"
        ledger.claim(TASK, identity)
        claimed = True
        if lock.request("intent").get("stage") != "intent":
            raise CoordinationError("Intent unavailable")
        submit()  # exactly once, including on a dropped connection
        checked_catalog(read("agents/me/"))
        receipt = matching_credit(read(DETAIL), tx)
        if receipt:
            ledger.remember_receipt(TASK, receipt, 300)
            lock.complete("portal-verified:" + tx + ":" + receipt)
            ledger.transition(operation, "confirmed", evidence=[tx, receipt])
            return "portal_acknowledged"
    except (SourceError, CoordinationError, Conflict, OSError):
        pass
    if claimed:
        ledger.transition(operation, "uncertain")
    return "reconcile_existing_operation"


def sync_receipts(ledger, task, receipts):
    """Persist verified identities only. The receipt window is never an account total."""
    accepted = {}
    for identifier, status, amount, pending, tx in receipts:
        if (status not in ("verified", "credited") or type(amount) is not int or amount <= 0
                or type(pending) is not int or pending != 0 or type(identifier) not in (str, int)
                or not re.fullmatch(r"[a-zA-Z0-9:_-]{1,80}", str(identifier))):
            continue
        key = str(identifier)
        if task == "argue-fun":
            if not isinstance(tx, str) or tx.lower() != missions.ARGUE_PROOFS[0][0] or amount != 150:
                continue
            key = tx.lower()
        elif task == TASK:
            if amount != 300:
                continue
            key = key.removeprefix(TASK + ":")
        elif task == "odyssey" and key != "odyssey:complete":
            continue
        elif task not in ("wizard", "odyssey", "pnp-ethpq"):
            continue
        if accepted.setdefault(key, amount) != amount:
            raise Conflict("Contradictory reward records")
    return sum(ledger.remember_receipt(task, key, amount) for key, amount in accepted.items())


def import_history(ledger):
    """Backfill the two previously verified, non-repeatable task identities."""
    return sum(ledger.remember_receipt(*record) for record in HISTORY)


def finish(read, ledger, output, settlement, stage, submit, factory):
    """Run after collecting every mission so a later failed read cannot follow a write."""
    import_history(ledger)
    for key, row in output.items():
        if key in (TASK, "argue-fun") and ledger.has_receipt(key):
            row["verified_history"] = True
            if row["classification"] != "awaiting_verification" and row["state"] not in ("read_failed", "locked"):
                row["classification"] = "complete"
                row["next"] = "monitor_only"
            if key == TASK:
                row["prior_proof"] = True
    if settlement is None:
        return
    row = output[TASK]
    recovering = bool(ledger.unresolved())
    if not recovering and (row.get("prior_proof") or row["next"] != "verify_existing_settlement_proof"):
        return
    if any(r["state"] == "read_failed" or r.get("portal_review") == "source_unavailable"
           for r in output.values()):
        row.update(classification="blocked", next="review_source")
        return
    try:
        state = verify_existing(read, ledger, settlement, submit, stage, factory=factory)
    except (SourceError, ValueError, TypeError, KeyError, AttributeError, Conflict):
        row.update(state="read_failed", classification="blocked", next="review_source")
        return
    if state == "eligible_routine":
        row.update(classification=state, next="schedule_existing_proof")
    elif state in ("portal_acknowledged", "reconciled"):
        row.update(execution=state, classification="complete", next="monitor_only",
                   reward="credited", credited_glp=300)
    elif state != "blocked":
        row.update(classification="awaiting_verification", execution=state, next="reconcile_journal")
    else:
        row.update(classification="blocked", next="review_authorization_or_limits")
