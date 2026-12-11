"""Read official listings and shortlist opportunities for review without entering them."""

import argparse
import json
import re
from datetime import UTC, datetime

from .missions import MARKET, OUSD, TRANSFER, _events, _topic
from .sources import (
    ADDRESS,
    HASH,
    KEY,
    WALLET,
    SourceError,
    final_receipt,
    get_json,
    rpc,
)

TASKMARKET = "https://api.taskmarket.dev/api/"
CHALLENGES = "https://pnp.fun/ethereum-pq/bounties.json"
ACTIVITY = "https://pnp.fun/ethereum-pq/activity.json"
CHANGELOG = "https://ethpq.org/changelog.json"
TRACKS = ("post-quantum-signatures", "keccak-proving", "verified-ethereum", "pq-evm-blueprints", "pq-ratchets", "pq-theory")
RECORD = re.compile(r"pr-([1-9][0-9]{0,5})-[0-9a-f]{12}-[0-9a-f]{12}")
SUBMITTED_TARGETS = {"leanpcs-privacy-piop-sumcheck-evm", "leansphincs-144bit-wotsc-leaf-evm"}
UNRESOLVED_EQUIVALENCE = {"leanpcs-gf128-mulfield-coset8-evm"}
NETWORKS = {4217: "OUSD", 8453: "USDC"}
# https://docs.taskmarket.dev/smart-contracts/overview
ESCROW = {4217: (MARKET, OUSD), 8453: ("0xddc6cc3e4d11c1f3527b867c7dad4ed9869c33f7",
                                   "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913")}
BASE_RELAYER = "0x3c0820e2dabd5feae1fd03b78079dee15c7f83d8"
CODE = re.compile(r"TSK-[A-Z0-9]{8}")
AMOUNT = re.compile(r"[0-9]{1,78}")
TASK_CREATED = "0xe0dc4072f8420c56e984e9c6eec7bad2e5616825f0d1ca581bd96ff3e8eec948"
# Taskmarket's public submission fee schedule ends the bounty free tier at 50 entries.
BOUNTY_FREE_SUBMISSION_LIMIT = 50
TOPICS = (
    ("formal verification", re.compile(r"\b(lean\s*4?|formal proof|formal verification|theorem proving)\b", re.IGNORECASE)),
    ("technical documentation", re.compile(r"\b(documentation|write a short summary|summarize|technical guide)\b", re.IGNORECASE)),
    ("software engineering", re.compile(r"\b(unit tests?|regression tests?|bug fix|code review|software testing|implement a)\b", re.IGNORECASE)),
)


def worker_candidate(task, chain, now):
    code, digest = task.get("referenceCode"), task.get("id")
    terms = task.get("terms")
    if (not isinstance(code, str) or not CODE.fullmatch(code) or not isinstance(digest, str) or not HASH.fullmatch(digest)
            or task.get("chainId") != chain or task.get("status") != "open" or task.get("taskVisibility") != "public"
            or task.get("hasAccessPassword") or task.get("mode") not in ("claim", "bounty")
            or task.get("submissionWindowOpen") is not True or task.get("stakeRequired") is not False
            or not isinstance(terms, dict) or terms.get("stakeRequired") is not False
            or type(terms.get("stakeBps")) is not int or terms["stakeBps"] != 0):
        return None
    reward, expiry = task.get("netReward"), task.get("expiryTime")
    if not isinstance(reward, str) or not AMOUNT.fullmatch(reward) or int(reward) == 0 or not isinstance(expiry, str):
        return None
    try:
        deadline = datetime.fromisoformat(expiry)
        if deadline.tzinfo is None or deadline <= now:
            return None
    except ValueError:
        return None
    description = task.get("description")
    if not isinstance(description, str):
        return None
    categories = [name for name, keyword in TOPICS if keyword.search(description[:800])]
    if not categories:
        return None
    count = task.get("submissionCount")
    count = count if type(count) is int and count >= 0 else None
    fee = "verify_at_entry"
    if task["mode"] == "bounty" and count is not None and count >= BOUNTY_FREE_SUBMISSION_LIMIT:
        fee = "global_free_quota_exhausted"
    checks = task.get("verifiedBy")
    return {"reference": code, "task_id": digest, "chain": chain, "token": NETWORKS[chain],
            "net_reward_base_units": reward, "mode": task["mode"], "deadline": deadline.astimezone(UTC).isoformat(),
            "categories": categories, "review": "required", "worker_fee": fee,
            "verification_required": bool(checks) if isinstance(checks, list) else None, "submissions": count}


def verify_funding(task, chain, read):
    digest, task_id, requester, stake = (task.get(k) for k in ("escrowTxHash", "id", "requester", "reward"))
    if (not isinstance(digest, str) or not HASH.fullmatch(digest) or not isinstance(task_id, str) or not HASH.fullmatch(task_id)
            or not isinstance(requester, str) or not ADDRESS.fullmatch(requester)
            or not isinstance(stake, str) or not AMOUNT.fullmatch(stake) or not 0 < int(stake) < 2**256):
        return None
    market, token = ESCROW[chain]
    receipt = final_receipt(read, chain, digest)
    if receipt is None:
        return None
    amount = f"0x{int(stake):064x}"
    created = [data for topics, data in _events(receipt, market, TASK_CREATED)
               if topics[:3] == [TASK_CREATED, task_id.lower(), _topic(requester)] and data[:66] == amount]
    transfers = [data for topics, data in _events(receipt, token, TRANSFER)
                 if len(topics) == 3 and topics[2] == _topic(market) and data == amount and
                 (chain == 4217 or topics[1] in {_topic(requester), _topic(BASE_RELAYER)})]
    return digest.lower() if len(created) == len(transfers) == 1 else None


def workers(get=get_json, read=rpc, now=None):
    now = datetime.now(UTC) if now is None else now
    candidates, errors = [], []
    try:
        identity = get(f"{TASKMARKET}agents/{WALLET}/verification")
    except SourceError:
        identity = {}
    tap = None
    if isinstance(identity, dict) and str(identity.get("wallet", "")).lower() == WALLET:
        checks = identity.get("verifications")
        for record in checks if isinstance(checks, list) else ():
            if (isinstance(record, dict) and record.get("provider") == "tap" and record.get("kind") == "verifier"
                    and record.get("state") in ("verified", "unverified")):
                tap = record["state"]
    for chain in NETWORKS:
        try:
            payload = get(f"{TASKMARKET}tasks?chainId={chain}&status=open&limit=30")
            rows = payload.get("tasks") if isinstance(payload, dict) else None
            if not isinstance(rows, list):
                raise SourceError("Invalid Taskmarket listing")
        except SourceError:
            errors.append(chain)
            continue
        for row in rows[:30]:
            if isinstance(row, dict) and (listed := worker_candidate(row, chain, now)) is not None:
                checks = row.get("verifiedBy")
                if listed["verification_required"] is False:
                    listed["identity_gate"] = "no_listed_requirement"
                elif checks == ["tap:identity:verified"] and tap == "unverified":
                    listed["identity_gate"] = "tap_unverified"
                else:
                    listed["identity_gate"] = "review_required"
                candidates.append((listed, row))
    candidates.sort(key=lambda pair: (pair[0]["worker_fee"] == "global_free_quota_exhausted",
                                      pair[0]["verification_required"] is not False,
                                      pair[0]["submissions"] if pair[0]["submissions"] is not None else float("inf"),
                                      -int(pair[0]["net_reward_base_units"])))
    for candidate, source in candidates[:3]:
        try:
            funding = verify_funding(source, candidate["chain"], read)
        except (SourceError, TypeError, KeyError, ValueError):
            funding = None
        if funding:
            candidate["finalized_funding_tx"] = funding
    return {"observed_at": now.isoformat(), "chain_read_failures": errors, "candidates": [row for row, _ in candidates]}


def research_opportunities(get=get_json):
    program = get(CHALLENGES)
    try:
        activity = get(ACTIVITY)
    except SourceError:
        activity = None
    tracks = activity.get("tracks") if isinstance(activity, dict) else None
    activity_available = isinstance(tracks, dict)
    ratchets = program.get("ratchets", {})
    targets = []
    for target in ratchets.get("targets", []):
        identifier = target.get("id") if isinstance(target, dict) else None
        if (not isinstance(identifier, str) or not KEY.fullmatch(identifier) or identifier in SUBMITTED_TARGETS
                or target.get("status") == "closed"):
            continue
        checker = target.get("checker")
        if checker not in {"evm-equivalence-v1", "evm-staged-keccak-v1", "evm-staged-sphincs-v1", "keccak24-circuit-v1"}:
            continue
        verification = ("resolve_equivalence" if identifier in UNRESOLVED_EQUIVALENCE else
                        "known_toolchain" if checker == "evm-equivalence-v1" else "new_toolchain")
        targets.append({"id": identifier, "checker": checker, "local_toolchain_known": checker == "evm-equivalence-v1",
                        "verification_priority": verification,
                        "review": "confirm_live_frontier_overlap_and_merit", "personal_credit": "unverified"})
    order = {"known_toolchain":0, "new_toolchain":1, "resolve_equivalence":2}
    targets.sort(key=lambda row: (order[row["verification_priority"]], row["id"]))
    return {"activity_status": "available" if activity_available else "unavailable",
            "activity_checked_at": activity.get("checkedAt") if activity_available else None,
            "tracks": [track for track in TRACKS if track in tracks] if activity_available else [],
            "targets": targets, "excluded_active_submissions": sorted(SUBMITTED_TARGETS)}


def research_leads(get=get_json):
    """Persist structured public signals for review. Upstream text never enters the experiment queue."""
    activity = get(ACTIVITY)
    changelog = get(CHANGELOG)
    program = get(CHALLENGES)
    tracks, entries = activity.get("tracks"), changelog.get("entries")
    ratchets = program.get("ratchets")
    if not isinstance(ratchets, dict) or not isinstance(ratchets.get("targets"), list):
        raise SourceError("Incomplete official ratchet directory")
    if not isinstance(tracks, dict) or not isinstance(entries, list) or not all(track in tracks for track in TRACKS):
        raise SourceError("Incomplete official research directories")
    tracked = []
    for track in TRACKS:
        rows = tracks[track].get("rows") if isinstance(tracks[track], dict) else None
        if not isinstance(rows, list):
            raise SourceError("Incomplete official contribution activity")
        records = {}
        for row in rows:
            record = row.get("id") if isinstance(row, dict) else None
            match = RECORD.fullmatch(record) if isinstance(record, str) else None
            if match and row.get("season0") is False and type(row.get("final")) is bool:
                records[record] = (int(match[1]), row["final"], row.get("creditedProof") is True)
        recent = sorted({number for number, _, _ in records.values()}, reverse=True)[:5]
        changes = sorted({entry["date"] for entry in entries if isinstance(entry, dict)
                          and isinstance(entry.get("date"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry["date"])
                          and isinstance(entry.get("tracks"), list) and track in entry["tracks"]}, reverse=True)[:1]
        tracked.append({"track": track, "latest_prs": recent, "listed_in_review": sum(not final for _, final, _ in records.values()),
                        "listed_credited_proofs": sum(final and credit for _, final, credit in records.values()),
                        "latest_changelog_date": changes[0] if changes else None, "stage": "review_required"})
    sources = {ACTIVITY: activity, CHALLENGES: program}
    snapshot = research_opportunities(sources.__getitem__)
    return {"tracks": tracked, "ratchets": snapshot["targets"], "excluded_active_submissions": snapshot["excluded_active_submissions"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=("workers", "research"))
    args = parser.parse_args()
    try:
        result = workers() if args.source == "workers" else research_opportunities()
    except (SourceError, TypeError, ValueError, AttributeError):
        raise SystemExit("Opportunity data unavailable") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
