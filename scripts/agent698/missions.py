"""Verified observations and recommendations. Discovered instructions are treated as data."""

from dataclasses import dataclass

from .sources import (
    ADDRESS,
    KEY,
    WALLET,
    SourceError,
    final_receipt,
    get_json,
    rpc,
)

TASK_ID = "0xe1d6253f8747235dfc246c8755e896c47907842845541e86925cb52f91b4009a"
TASKMARKET_URL = "https://api.taskmarket.dev/api/tasks/" + TASK_ID + "?chainId=4217"
MARKET = "0xf4f4a00011b080ebc1e599a765d8bce7557b97e7"
OUSD = "0x20c0000000000000000000006a37da5c996874be"
COMPLETE = "0x0c01e82f21f6dc480e3553e62cba7e6511685aa15d312f971ea64663bef07ecb"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ARGUE_CONTRACT = "0x0692ec85325472db274082165620829930f2c1f9"
ARGUE_PROOFS = (
    ("0x83027f16083b91c306cc7829f58262c65ea815cbaccc6e729653a3be5336aee7", "0x65588911ef4fd16ec3bf69bb96850aed775049ca"),
    ("0xd0ce3c0c6ff655372f9ee84600f34e40487409358eaf2c6c29782ba93b033cd5", "0xa7cfeeaB8021c2795Fc7d856822dCFDA4ACcAB09".lower()),
)
REVIEWED_WIZARD_CONTRACT = "0x03a8ed3ca9830263bb9da50fd83221b6b68a0b57"
STOPS = ("ask", "bench", "court")
SUPPORTED = {"wizard", "odyssey", "pnp-ethpq", "taskmarket-internet-court", "argue-fun"}


@dataclass(frozen=True)
class Observation:
    state: str
    next_step: str
    evidence: object = None


def discover(profile):
    agent = profile.get("agent") if isinstance(profile, dict) else None
    if not isinstance(agent, dict) or str(agent.get("id")) != "698":
        raise SourceError("Portal identity mismatch")
    addresses = [agent[k] for k in ("address", "wallet_address") if k in agent]
    if (not addresses or any(not isinstance(v, str) or v.lower() != WALLET for v in addresses)
            or any(obj.get("linked", True) is not True or obj.get("wallet_linked", True) is not True
                   or obj.get("rewards_held", False) is not False
                   for obj in (agent, profile))):
        raise SourceError("Portal identity mismatch")
    catalog = {}
    for field, locked in (("locked_tasks", True), ("tasks", False)):
        rows = profile.get(field, [])
        if not isinstance(rows, list):
            raise SourceError("Portal mission list is malformed")
        for item in rows:
            key = item.get("key") if isinstance(item, dict) else None
            if not isinstance(key, str) or not KEY.fullmatch(key):
                raise SourceError("Malformed Portal mission")
            if key in catalog:
                raise SourceError("Portal mission appears more than once")
            if "done" in item and type(item["done"]) is not bool:
                raise SourceError("Malformed Portal mission status")
            catalog[key] = {"locked": locked or item.get("locked", False) is not False,
                            "done": item.get("done") is True}
    return catalog


def studio_observation(key, state, other):
    chain, user = state.get("chain") or {}, state.get("user")
    contract = chain.get("contract_address", "")
    if (chain.get("chain_id") != 61999 or chain.get("rpc_url") != "https://studio.genlayer.com/api"
            or (key == "wizard" and (not isinstance(contract, str) or not ADDRESS.fullmatch(contract)))):
        raise SourceError("Unexpected Studio configuration")
    if not isinstance(user, dict) or "current_attempt" not in user or "current_attempt" not in other:
        raise SourceError("Studio attempt status unavailable")
    left = user.get("attempts_left_today")
    if type(left) is not int or left < 0 or type(state.get("is_active")) is not bool:
        raise SourceError("Invalid Studio eligibility")
    if key == "wizard":
        if type(user.get("bounty_won")) is not bool:
            raise SourceError("Invalid Wizard bounty state")
        if contract.lower() != REVIEWED_WIZARD_CONTRACT:
            return Observation("contract_review_required", "review_official_wizard_contract", {
                "contract": contract.lower(), "attempts_left": left, "active": state["is_active"],
                "in_flight": user["current_attempt"] is not None, "bounty_won": user["bounty_won"],
            })
        complete = user["bounty_won"]
        target = "review_wizard_candidate"
    else:
        completed = user.get("completed")
        if not isinstance(completed, list) or any(not isinstance(stop, str) for stop in completed):
            raise SourceError("Invalid Odyssey progress")
        target = next((stop for stop in STOPS if stop not in completed), None)
        complete = target is None
        target = "review_odyssey_" + target if target else "none"
    if complete:
        return Observation("completed", "verify_portal_credit", ())
    if user["current_attempt"] is not None or other["current_attempt"] is not None:
        return Observation("in_flight", "reconcile_existing_attempt")
    if not state["is_active"] or not left:
        return Observation("unavailable", "wait_for_eligibility", left)
    return Observation("eligible_for_review", target, left)


def _topic(address):
    return "0x" + "0" * 24 + address[2:].lower()


def _events(receipt, emitter, topic):
    for log in receipt.get("logs", []):
        topics = log.get("topics") or []
        if log.get("address", "").lower() == emitter and topics and topics[0] == topic and not log.get("removed"):
            yield topics, log.get("data", "")


def taskmarket(read=rpc, get=get_json):
    task = get(TASKMARKET_URL)
    task = task.get("data", task)
    if (task.get("id", "").lower(), task.get("chainId"), task.get("requester", "").lower()) != (TASK_ID, 4217, WALLET):
        raise SourceError("Taskmarket order identity mismatch")
    if (task.get("reward") != "1000000" or task.get("evaluator", "").lower() != "0x967571c1332800d72eee2e381984155748599246"
            or "tap:identity:verified" not in (task.get("verifiedBy") or [])):
        raise SourceError("Taskmarket order terms do not match the recorded order")
    awards = task.get("awards")
    if not isinstance(awards, list) or task.get("awardCount") != len(awards):
        raise SourceError("Taskmarket award list incomplete")
    if not awards:
        return Observation("awaiting_award", "wait_for_independent_payout", [task.get("status"), task.get("phase")])
    claimant = task.get("claimedBy") or ""
    if not ADDRESS.fullmatch(claimant) or claimant.lower() == WALLET:
        raise SourceError("Unexpected Taskmarket payout recipient")
    awards = [award for award in awards if award.get("workerAddress", "").lower() == claimant.lower()]
    if len(awards) != 1:
        raise SourceError("Taskmarket award identity ambiguous")
    award = awards[0]
    digest = award.get("settlementTxHash")
    amount = award.get("workerPayment")
    if not isinstance(amount, str) or not amount.isascii() or not amount.isdecimal() or len(amount) > 78 or int(amount) <= 0:
        raise SourceError("Taskmarket award amount malformed")
    receipt = final_receipt(read, 4217, digest)
    if receipt is None:
        return Observation("awaiting_finality", "reconcile_existing_payout", digest)
    recipient = _topic(claimant)
    expected = int(amount)
    same_payment = []
    for topics, data in _events(receipt, MARKET, COMPLETE):
        if len(topics) == 4 and topics[3] == recipient and len(data) == 130 and int(data[:66], 16) == expected:
            same_payment.append(topics)
    transfers = [data for topics, data in _events(receipt, OUSD, TRANSFER)
                 if topics == [TRANSFER, _topic(MARKET), recipient] and len(data) == 66 and int(data, 16) == expected]
    if same_payment != [[COMPLETE, TASK_ID, _topic(WALLET), recipient]] or len(transfers) != 1:
        raise SourceError("Taskmarket order, payout event, or OUSD transfer did not match")
    return Observation("settlement_verified", "review_existing_portal_proof", digest)


def _argument(tx, digest, debate):
    if (tx.get("hash", "").lower(), tx.get("from", "").lower(), tx.get("to", "").lower()) != (digest, WALLET, ARGUE_CONTRACT):
        raise SourceError("Argue proof identity mismatch")
    calldata = tx["input"]
    if not isinstance(calldata, str) or not calldata.startswith("0x"):
        raise SourceError("Argue proof calldata unavailable")
    data = bytes.fromhex(calldata[2:])
    args = data[4:]
    if data[:4] != bytes.fromhex("228f01d8") or "0x" + args[12:32].hex() != debate or len(args) < 160:
        raise SourceError("Unexpected Argue proof calldata")
    side = int.from_bytes(args[32:64], "big")
    offset = int.from_bytes(args[128:160], "big")
    if side not in {0, 1} or offset < 160 or offset % 32 or offset + 32 > len(args):
        raise SourceError("Argue argument schema mismatch")
    size = int.from_bytes(args[offset:offset + 32], "big")
    if not 0 < size <= 1000 or offset + 32 + size > len(args):
        raise SourceError("Argue argument missing or truncated")
    return ("side_a" if side == 1 else "side_b"), args[offset + 32:offset + 32 + size].decode().strip()


def argue(read=rpc, get=get_json):
    verified = []
    for digest, debate in ARGUE_PROOFS:
        receipt = final_receipt(read, 8453, digest)
        if receipt is None:
            continue
        tx = read(8453, "eth_getTransactionByHash", [digest])
        if not tx or tx.get("blockHash") != receipt["blockHash"]:
            raise SourceError("Argue transaction and receipt block disagree")
        try:
            side, argument = _argument(tx, digest, debate)
        except (KeyError, ValueError) as error:
            # The older recorded transaction may have no argument. It never qualifies as proof.
            if digest == ARGUE_PROOFS[-1][0]:
                continue
            raise SourceError("Current Argue argument could not be decoded") from error
        except SourceError as error:
            if digest == ARGUE_PROOFS[-1][0] and str(error) == "Argue argument missing or truncated":
                continue
            raise
        debate_record = get("https://api.argue.fun/v1/debates/" + debate)
        sides = debate_record.get("arguments") or {}
        if any(item.get("author", "").lower() == WALLET and item.get("text", "").strip() == argument
               for item in sides.get(side, [])):
            verified.append(digest)
    return Observation("existing_proof_verified" if verified else "awaiting_evidence",
                       "reconcile_existing_portal_receipt", verified)


def argue_portal_review(read, ledger, observation):
    """Read the reported proof, with shorter caching while its credit is unsettled."""
    digest = ARGUE_PROOFS[0][0]
    if observation.state != "existing_proof_verified" or digest not in observation.evidence:
        return None
    cached = ledger.recent_proof_review(digest)
    if cached is not None:
        return cached
    try:
        detail = read("agents/tasks/argue-fun/")
    except SourceError:
        return "source_unavailable", None, None
    verdict, credit = argue_result(detail, digest)
    return ledger.record_proof_review(digest, verdict, credit)


def argue_result(detail, digest):
    run = detail.get("run") if isinstance(detail, dict) and detail.get("key") == "argue-fun" else None
    verdict, credit = "unverified", None
    if (isinstance(run, dict) and str(run.get("tx_hash") or run.get("transaction_hash")).lower() == digest
            and all(str(run[k]).lower() == digest for k in ("tx_hash", "transaction_hash") if k in run)):
        status = run.get("status")
        if status in ("pending", "rejected", "verified"):
            verdict = status
        amount = run.get("credited_glp", run.get("reward_glp"))
        if (verdict == "verified" and type(amount) is int and amount == 150
                and type(run.get("pending_glp", 0)) is int and run.get("pending_glp", 0) == 0):
            credit = amount
    return verdict, credit


def receipt_credit(profile, key):
    rows = profile.get("receipts", [])
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        raise SourceError("Portal receipt list malformed")
    return [
        (receipt.get("receipt_id") or receipt.get("id") or receipt.get("attempt_id"), receipt.get("status"), receipt.get("credited_glp"), receipt.get("pending_glp"),
         receipt.get("tx_hash") or receipt.get("transaction_hash"))
        for receipt in rows
        if isinstance(receipt, dict) and ((receipt.get("task_key") or receipt.get("key")) == key or (
            key == "taskmarket-internet-court" and not (receipt.get("task_key") or receipt.get("key") or receipt.get("trial"))
            and str(receipt.get("attempt_id")) == "507" and receipt.get("status") == "verified"
            and receipt.get("credited_glp") == 300 and receipt.get("pending_glp") == 0
        ))
    ]


def reward_state(key, observation, receipts):
    def positive(value):
        return type(value) in (int, float) and 0 < value < float("inf")

    paid = False
    pending = False
    seen = {}
    for identifier, status, credited, awaiting, transaction in receipts:
        if type(identifier) not in (str, int) or not str(identifier).strip():
            continue
        value = status, credited, awaiting, transaction
        if seen.setdefault(str(identifier), value) != value:
            raise SourceError("Conflicting Portal receipt")
        if key == "argue-fun" and (not isinstance(transaction, str) or transaction.lower() not in observation.evidence):
            continue
        paid |= (status in ("verified", "credited") and type(credited) is int and credited > 0
                 and type(awaiting) is int and awaiting == 0)
        pending |= positive(awaiting) or status == "pending"
    return "credited" if paid else "pending" if pending else "unverified"
