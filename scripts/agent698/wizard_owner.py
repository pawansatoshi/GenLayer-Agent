"""Local, read-only owner tools. Never invoked by the unattended runner."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from scripts import wizard as w
from . import account_audit, routine, wizard_daily, wizard_review


def approved_moves(portal, history, queue):
    """Return only original, explicitly approved entries. No fallback text."""
    profile = portal.request("agents/me/")
    catalog = routine.checked_catalog(profile)
    w.require("wizard" in catalog and not catalog["wizard"]["locked"], "Wizard unavailable")
    previous = history["attempts"][-1]
    w.require(previous.get("verdict") == "kept" and w.tx_hash(previous.get("tx")), "Unverified last move")
    report = wizard_daily.snapshot(portal, history)
    w.require(report["state"] == "eligible_for_review" and report.get("latest_receipt_verified")
              and report.get("coin_available") and not history.get("bounty_won"), "Review unavailable")
    # Refresh account and cross-game state immediately before owner display.
    profile = portal.request("agents/me/")
    catalog = routine.checked_catalog(profile)
    w.require("wizard" in catalog and not catalog["wizard"]["locked"], "Wizard unavailable")
    wizard, other = portal.request("wizard/"), portal.request("trials/")
    remaining = routine.account_quota(wizard["user"])
    status = account_audit.wizard_audit(wizard, other)
    w.require(status["review_allowed"] and remaining and remaining == report["attempts_left"],
              "Account quota or eligibility changed or unknown")
    w.require(queue.get("agent") == 698 and isinstance(queue.get("entries"), list), "Invalid review queue")
    entries = [e for e in queue["entries"] if isinstance(e, dict)
               and e.get("owner_approved") is True and e.get("original") is True]
    approved = wizard_review.review_plan(report, history, {"agent": 698, "entries": entries})
    selected = {(m["family"], m["argument_sha256"]) for m in approved["reviewed_candidates"]}
    moves = []
    for item in entries:
        if (item.get("reviewed") is not True or item.get("after_attempt") != report["latest_recorded_attempt"]
                or item.get("contract") != report["contract"]):
            continue
        text = item["argument"]
        digest = hashlib.sha256(w.canonical_text(text).encode()).hexdigest()
        key = (item["family"], digest)
        if key in selected:
            selected.remove(key)
            moves.append(text)
    return moves


def reconcile(portal, identifier, client_factory=w.studio_client):
    """Match a specific manual attempt, chain result and associated receipt separately."""
    identifier = w.attempt_id(identifier)
    profile = portal.request("agents/me/")
    routine.checked_catalog(profile)
    attempt = portal.attempt(identifier)
    w.require(w.attempt_id(attempt.get("id")) == identifier, "Attempt mismatch")
    verdict = attempt.get("status")
    if verdict in w.PENDING_STATUSES:
        return {"state": "pending", "attempt": identifier, "credited_glp": None}
    w.require(verdict in ("given", "kept"), "Unconfirmed result")
    tx = w.tx_hash(attempt.get("tx_hash") or attempt.get("transaction_hash"))
    w.verify_portal_hash(attempt, tx)
    w.verify_finality(client_factory().get_transaction(tx), tx)
    matches = set()
    for r in profile["receipts"]:
        if (r.get("task_key") or r.get("key")) != "wizard" or str(r.get("attempt_id")) != str(identifier):
            continue
        w.require(w.tx_hash(r.get("tx_hash") or r.get("transaction_hash")) == tx,
                  "Unlinked attempt receipt")
        w.verify_portal_hash(r, tx)
        credit, pending = r.get("credited_glp"), r.get("pending_glp")
        rid = r.get("receipt_id", r.get("id"))
        w.require(type(rid) in (str, int) and re.fullmatch(r"[a-zA-Z0-9:_-]{1,80}", str(rid))
                  and type(credit) is int and credit >= 0
                  and type(pending) is int and pending >= 0 and r.get("status") in ("verified", "pending"),
                  "Unconfirmed receipt")
        matches.add((str(rid), r["status"], credit, pending))
    w.require(len(matches) <= 1, "Conflicting receipts")
    result = {"state": "finalized", "attempt": identifier, "verdict": verdict,
              "credited_glp": None, "pending_glp": None}
    if matches:
        receipt_id, status, credit, pending = matches.pop()
        result["receipt_id"] = receipt_id
        result["pending_glp"] = pending
        if status == "verified" and pending == 0:
            result["credited_glp"] = credit
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--show", action="store_true")
    mode.add_argument("--attempt")
    parser.add_argument("--queue", type=Path, default=wizard_review.QUEUE)
    args = parser.parse_args()
    if os.getenv("CI") or os.getenv("GITHUB_ACTIONS") or not sys.stdout.isatty():
        raise SystemExit("Owner terminal required")
    try:
        portal = w.Portal(os.environ.get("GENLAYER_PORTAL_API_KEY", "").strip())
        if args.show:
            result = {"mode": "manual_only", "moves": approved_moves(
                portal, w.read_history(), wizard_review.load_queue(args.queue))}
        else:
            result = reconcile(portal, args.attempt)
        print(json.dumps(result, ensure_ascii=True))
    except Exception:
        raise SystemExit("Owner review unavailable. Check profile, approval, quota, attempt and finality.") from None


if __name__ == "__main__":
    main()
