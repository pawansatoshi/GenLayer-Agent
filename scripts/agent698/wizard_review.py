"""Prepare a read-only daily review plan from an explicitly reviewed local queue.

No network writes, signing, strategy generation or optimization against the game.
"""
import hashlib
import json
from pathlib import Path

from scripts import wizard as w

QUEUE = Path(__file__).resolve().parents[2] / "learning/wizard-review-queue.json"


def review_plan(report, history, queue):
    w.require(queue.get("agent") == w.AGENT_ID, "Review queue agent mismatch")
    entries = queue.get("entries")
    w.require(isinstance(entries, list), "Review queue missing")
    last_id = history["attempts"][-1]["id"]
    used = set()
    selected = []
    for entry in entries:
        w.require(isinstance(entry, dict), "Invalid review entry")
        family = entry.get("family")
        argument = entry.get("argument")
        w.require(isinstance(family, str) and family.strip() and isinstance(argument, str)
                  and 1 <= len(argument) <= 1000 and argument.strip(), "Invalid gameplay review entry")
        normalized = w.canonical_text(argument)
        family_key = w.strategy_family(family)
        digest = hashlib.sha256(normalized.encode()).hexdigest()
        if (digest in used or family_key in used or w.candidate_used(history, family, argument)
                or entry.get("reviewed") is not True or entry.get("after_attempt") != last_id
                or entry.get("contract") != report.get("contract")):
            continue
        used.update((digest, family_key))
        selected.append({"family":family, "argument_sha256":digest})
    cap = min(5, report["attempts_left"]) if report["state"] == "eligible_for_review" else 0
    selected = selected[:cap]
    return {
        "mode": "review_only", "reviewed_candidates": selected,
        "candidate_count": len(selected), "daily_cap": cap,
        "prior_wins": report["history"]["given_attempts"],
        "winning_strategy_verified": report["history"]["given_attempts"] > 0,
        "next": "review_ordinary_gameplay" if selected else (
            "new_reviewed_candidates_needed" if cap else report["state"]),
        "automatic_signing": False,
    }


def load_queue(path=QUEUE):
    return json.loads(path.read_text(encoding="utf-8"))
