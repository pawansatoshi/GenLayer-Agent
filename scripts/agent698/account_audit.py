"""Read-only account eligibility and Argue.fun receipt audit for Agent 698."""
import json
import os
from datetime import datetime, timezone

from . import missions
from .sources import SourceError, portal


def wizard_audit(wizard, odyssey):
    observed = missions.studio_observation("wizard", wizard, odyssey.get("user") or {})
    bounty = wizard.get("bounty")
    if not isinstance(bounty, dict):
        return {"state": "bounty_unknown", "review_allowed": False}
    count, maximum = bounty.get("winners_count"), bounty.get("max_winners")
    if type(count) is not int or type(maximum) is not int or not 0 <= count <= maximum or maximum <= 0:
        return {"state": "bounty_unknown", "review_allowed": False}
    state = "bounty_closed" if count == maximum and observed.state != "completed" else observed.state
    if state == "unavailable" and wizard["is_active"] and wizard["user"]["attempts_left_today"] == 0:
        state = "quota_exhausted"
    return {
        "state": state,
        "remaining_reported": wizard["user"]["attempts_left_today"],
        "quota_scope": ("account" if wizard["user"].get("quota_scope") == "account"
                        else "portal_user_reported"),
        "account_remaining": (wizard["user"]["attempts_left_today"]
                              if wizard["user"].get("quota_scope") == "account" else None),
        "reset_time_verified": False,
        "winners_count": count,
        "max_winners": maximum,
        "review_allowed": state == "eligible_for_review",
        "write_authorized": False,
    }


def argue_audit(profile):
    expected = {digest.lower() for digest, _ in missions.ARGUE_PROOFS}
    paid = {}
    conflicts = set()
    for identifier, status, credited, pending, transaction in missions.receipt_credit(profile, "argue-fun"):
        if type(identifier) not in (int, str) or not str(identifier).strip():
            continue
        if not isinstance(transaction, str) or transaction.lower() not in expected:
            continue
        if status != "verified" or type(credited) is not int or credited <= 0 or pending != 0:
            continue
        key = str(identifier)
        entry = (transaction.lower(), credited)
        if key in paid and paid[key] != entry:
            conflicts.add(key)
        paid[key] = entry
    if conflicts or len(paid) > 1:
        return {"state": "review_receipt_conflict", "credited_glp": None}
    if not paid:
        return {"state": "support_confirmed_receipt_unverified", "credited_glp": None}
    identifier, (_, amount) = next(iter(paid.items()))
    return {
        "state": "portal_receipt_verified" if amount == 150 else "review_amount_mismatch",
        "receipt_id": identifier,
        "credited_glp": amount if amount == 150 else None,
    }


def audit(read):
    profile = read("agents/me/")
    catalog = missions.discover(profile)
    result = {"agent": 698, "checked_at": datetime.now(timezone.utc).isoformat(),
              "argue": argue_audit(profile), "write_authorized": False}
    # The recent list is a window. Never infer loss of a verified task payment from absence.
    result["argue"]["historical_verification"] = {"credited_glp": 150, "job": "151315551626"}
    if (result["argue"]["state"] == "support_confirmed_receipt_unverified"
            and "argue-fun" in catalog and not catalog["argue-fun"]["locked"]):
        detail = read("agents/tasks/argue-fun/")
        verdict, credit = missions.argue_result(detail, missions.ARGUE_PROOFS[0][0])
        result["argue"].update(state="task_verified" if credit else "recent_receipt_unavailable",
                               task_status=verdict, credited_glp=credit)
    if "wizard" not in catalog or catalog["wizard"]["locked"]:
        result["wizard"] = {"state": "not_available", "review_allowed": False}
    else:
        result["wizard"] = wizard_audit(read("wizard/"), read("trials/"))
    return result


def main():
    key = os.getenv("GENLAYER_PORTAL_API_KEY")
    if not key:
        print(json.dumps({"state": "credential_unavailable", "write_authorized": False}))
        return 1
    try:
        print(json.dumps(audit(lambda path: portal(key, path)), sort_keys=True))
        return 0
    except (SourceError, ValueError, TypeError, KeyError, AttributeError):
        print(json.dumps({"state": "read_failed", "write_authorized": False}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
