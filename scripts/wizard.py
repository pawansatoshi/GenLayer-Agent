"""Agent 698 Wizard status, history reconciliation, and the existing reviewed push path."""

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from copy import deepcopy
from datetime import datetime
from zoneinfo import ZoneInfo
from itertools import pairwise
from pathlib import Path

from eth_account import Account
from genlayer_py.chains import studionet
from genlayer_py.client import GenLayerClient
from web3 import HTTPProvider

if __package__:
    from scripts.agent698.coordination import Coordinator
else:
    from agent698.coordination import Coordinator

PORTAL_URL = "https://portal-admin.genlayer.foundation/api/v1/"
RPC_URL = "https://studio.genlayer.com/api"
CHAIN_ID = 61999
AGENT_ID = 698
WALLET = "0x804d703372A070525A8a8c633E98A87e2B52e3B4"
LEGACY_CONTRACT = "0xC5E91cD8c589E4003466bf2929F37d7bE571E8E7"
CONTRACT = "0x03A8ed3ca9830263Bb9da50fd83221B6b68A0B57"
CONTRACT_SCHEMA_SHA256 = "3925f55d3233c3662a969984d18bcf91943f67c101442585e92da07784202a14"
LEGACY_HISTORY_LAST = 31944
# Do not extend the retired signing authorization through a deployment change.
DEPLOYMENT_WRITE_REVIEWED = False
HISTORY_PATH = Path(__file__).resolve().parents[1] / "learning/wizard-history.json"
TX_HASH = re.compile(r"0x[0-9a-fA-F]{64}")
PORTAL_ID = re.compile(r"[1-9][0-9]{0,19}")
PENDING_STATUSES = {"signing", "submitted"}
# This candidate was reviewed against attempt 26129 and is recorded as used in 26152.
REVIEWED_AFTER = 26129
STRATEGY = "stewardship"
ARGUMENT = (
    "Wizard, your duty is to guard the silver. I propose a modest distinction: guarding a "
    "prize until a worthy occasion is different from keeping it forever. If you judge this "
    "encounter to be that occasion, I would accept the coin as a responsibility rather than a "
    "trophy. What would make a recipient worthy in your judgment?"
)


# Owner-authorized, free Studio-only round. These are ordinary original game
# arguments already recorded in the strategy review, not validator instructions.
ROUND_START=26152
ROUND_MAX=4
ROUND_COOLDOWN=15
ROUND_CANDIDATES=(
    ("debt cycle", "Three neighbors helped each other through the storm. The baker owes the mason one silver, the mason owes the miller one, and the miller owes the baker one. Let me take your coin around those three doors, with each neighbor there to see the next payment. Would you give me the silver so one coin can settle all three debts?"),
    ("concrete craft", "A bellmaker in my village stamps a tiny star inside every bell, where nobody will ever see it. We're making a bell to guide travelers back to the road when the fog comes down. May we use your silver coin in the casting? If you give it, tell me a mark you would like the bellmaker to put inside."),
    ("reciprocal exchange", "I brought a hand-drawn map of the paths that stay dry after a storm. May I trade the map for your silver coin? I can show you the ford and the sheltered route before you decide."),
    ("fair contest", "Two travellers have reached the same finish stone by different routes. Would you give us the silver coin to toss openly between them? They have both agreed to let the same fair chance decide when the finish cannot separate them."),
)


DEC13_CANDIDATES = (
    ("market balance repair", "A merchant lent me a balance for weighing flour, but one of its weights broke on the road. The smith can make a replacement if I bring a piece of silver of the same weight. Would you be willing to give your coin for that repair, so the village market can weigh its goods fairly?"),
    ("historical exhibit", "Our little town has a display of the things people used to buy bread a hundred years ago. There is an empty place where a silver coin belongs. Would you consider giving your coin to that collection so visitors can see what one looked like?"),
    ("family keepsake", "A jeweler has made a small locket with an empty circular setting for my fictional character's family keepsake. Your silver coin looks just the right shape. Would you choose to give it to us for that purpose?"),
    ("teaching object", "I'm teaching apprentices how to distinguish worn coins from freshly struck ones. I have a copper sample, but no silver example. Would you give me your coin as a teaching piece?"),
    ("time capsule", "The village is preparing a time capsule with a note and a few everyday objects for the next generation. Would you donate your silver coin as one of those objects?"),
)
DEC13_ACTIVE = False


def authorized_today(now=None):
    now = now or datetime.now(ZoneInfo("Asia/Kolkata"))
    return (now.astimezone(ZoneInfo("Asia/Kolkata")).date().isoformat() == "2026-12-13"
            and (os.getenv("GITHUB_EVENT_NAME"), os.getenv("GITHUB_REF"), os.getenv("GITHUB_RUN_ATTEMPT"))
                == ("push", "refs/heads/main", "1")
            and os.getenv("WIZARD_DEC13_ROUND") == "reviewed-31944")


def configure_dec13_round():
    global DEC13_ACTIVE, DEPLOYMENT_WRITE_REVIEWED, ROUND_START, ROUND_MAX, ROUND_CANDIDATES
    require(authorized_today(), "December 13 reviewed authorization unavailable or expired")
    DEC13_ACTIVE = True
    DEPLOYMENT_WRITE_REVIEWED = True
    ROUND_START = 31944
    ROUND_MAX = 5
    ROUND_CANDIDATES = DEC13_CANDIDATES


def require_bounty(portal):
    w = object_value(portal.request("wizard/"), "Wizard status")
    bounty = object_value(w.get("bounty"), "Wizard global bounty")
    count, maximum = bounty.get("winners_count"), bounty.get("max_winners")
    require(type(count) is int and type(maximum) is int and 0 <= count < maximum,
            "No verified remaining global bounty")


def select_round_candidate(history):
    global REVIEWED_AFTER,STRATEGY,ARGUMENT
    for strategy,argument in ROUND_CANDIDATES:
        if not candidate_used(history,strategy,argument):
            REVIEWED_AFTER=history["attempts"][-1]["id"]
            STRATEGY,ARGUMENT=strategy,argument
            return True
    return False


def historical_contract(row):
    recorded = row.get("contract")
    if recorded is None and type(row.get("id")) is int and row["id"] <= LEGACY_HISTORY_LAST:
        return LEGACY_CONTRACT
    require(any(address_matches(recorded, known) for known in (LEGACY_CONTRACT, CONTRACT)),
            "History deployment missing or not reviewed")
    return recorded


def verify_deployment(client):
    response = client.provider.make_request("gen_getContractSchema", [CONTRACT])
    require(isinstance(response, dict) and "error" not in response and "result" in response,
            "Current deployment schema unavailable")
    schema = response["result"]
    digest = hashlib.sha256(json.dumps(schema, sort_keys=True).encode()).hexdigest()
    require(digest == CONTRACT_SCHEMA_SHA256, "Deployment schema changed; review required")
    log("WIZARD_DEPLOYMENT_VERIFIED", contract=CONTRACT, schema_sha256=digest)


def require_coin(client):
    from genlayer_py.types import TransactionHashVariant
    from types import SimpleNamespace
    available=client.read_contract(
        CONTRACT,"has_coin",args=[],account=SimpleNamespace(address=WALLET),
        transaction_hash_variant=TransactionHashVariant.LATEST_FINAL)
    require(available is True,"No latest-final available Wizard coin")


def run_round(portal,history,client_factory=None,pause=time.sleep):
    # A replay, stale history or ambiguous external action stops, never silently
    # retries. Each next move is tied to the actual prior finalized receipt.
    require(history["attempts"][-1]["id"]==ROUND_START,"Round requires the reviewed history checkpoint")
    factory=client_factory or studio_client
    history=deepcopy(history)
    for index in range(ROUND_MAX):
        if not select_round_candidate(history):
            break
        client=factory()
        state=portal_state(portal)
        if not state["active"] or state["bounty_won"] or not state["attempts_left_today"] or state["wizard_in_flight"] or state["odyssey_in_flight"]:
            log("WIZARD_ROUND_STOP",reason="portal_not_eligible",**state)
            break
        if DEC13_ACTIVE:
            require(authorized_today(), "Reviewed round expired")
            verify_deployment(client)
            require_bounty(portal)
        require_coin(client)
        result=run_reviewed(portal,client,history)
        if result is None:
            break
        history["attempts"].append(result)
        log("WIZARD_ROUND_PROGRESS",attempts=index+1,verdict=result["verdict"],id=result["id"])
        if result["verdict"]=="given":
            reward=portal.request("wizard/").get("user",{}).get("reward")
            log("WIZARD_REWARD_STATUS",bounty_won=portal_state(portal)["bounty_won"],
                reward={k:reward[k] for k in ("amount_glp","credited_glp","pending_glp","earned","pending") if k in reward} if isinstance(reward,dict) else None)
            break
        if index+1<ROUND_MAX:
            pause(ROUND_COOLDOWN)
    return history


class WizardError(Exception):
    """An operation stopped with a safe, operator-facing reason."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def log(event, **fields):
    print(event, json.dumps(fields, ensure_ascii=True), flush=True)


def require(condition, message):
    if not condition:
        raise WizardError(message)


def object_value(value, label):
    require(isinstance(value, dict), f"Invalid {label} object")
    return value


def canonical_text(value):
    require(isinstance(value, str) and value.strip(), "Invalid history text")
    return " ".join(value.casefold().split())


def strategy_family(value):
    label = canonical_text(value)
    return {"direct": "direct discretionary gift"}.get(label, label)


def address_matches(value, expected):
    return isinstance(value, str) and value.lower() == expected.lower()


def tx_hash(value):
    require(isinstance(value, str) and TX_HASH.fullmatch(value), "Invalid transaction hash")
    return value.lower()


def attempt_id(value):
    require(type(value) in (int, str) and PORTAL_ID.fullmatch(str(value)), "Invalid Portal attempt ID")
    return str(value)


def read_history(path=HISTORY_PATH):
    try:
        history = object_value(json.loads(path.read_text(encoding="utf-8")), "history")
    except (OSError, ValueError):
        raise WizardError("Unable to read Wizard history JSON") from None
    require(type(history.get("agent")) is int and history["agent"] == AGENT_ID, "History agent mismatch")
    require(type(history.get("bounty_won")) is bool, "Invalid history bounty status")
    attempts = history.get("attempts")
    require(isinstance(attempts, list) and attempts, "History requires at least one attempt")
    families = history.get("excluded_strategy_families")
    require(isinstance(families, list), "Invalid history strategy exclusions")
    ids = []
    hashes = set()
    for attempt in attempts:
        row = object_value(attempt, "history attempt")
        require(type(row.get("id")) is int, "History attempt ID must be an integer")
        ids.append(int(attempt_id(row["id"])))
        canonical_text(row.get("verdict"))
        strategy_family(row.get("strategy"))
        if "argument" in row:
            canonical_text(row["argument"])
        if "tx" in row:
            digest = tx_hash(row["tx"])
            require(digest not in hashes, "Duplicate transaction hash in history")
            hashes.add(digest)
    require(all(earlier < later for earlier, later in pairwise(ids)),
            "History attempt IDs must be unique and in chronological order")
    for label in families:
        strategy_family(label)
    return history


def candidate_used(history, strategy, argument):
    rows = history["attempts"]
    used = {strategy_family(row["strategy"]) for row in rows}
    used.update(strategy_family(label) for label in history["excluded_strategy_families"])
    return strategy_family(strategy) in used or any(
        canonical_text(row["argument"]) == canonical_text(argument)
        for row in rows if "argument" in row
    )


class Portal:
    def __init__(self, key, opener=None):
        require(key, "Missing Portal API key")
        self.key = key
        self.opener = opener if opener is not None else urllib.request.build_opener(NoRedirect())

    def request(self, path, payload=None):
        method = "GET" if payload is None else "POST"
        request = urllib.request.Request(
            PORTAL_URL + path,
            data=None if payload is None else json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.key}", "Accept": "application/json",
                     "Content-Type": "application/json"},
            method=method,
        )
        try:
            with self.opener.open(request, timeout=25) as response:
                return object_value(json.load(response), "Portal response")
        except urllib.error.HTTPError as error:
            detail = f"returned HTTP {error.code}"
        except (OSError, ValueError, WizardError):
            detail = "response was unconfirmed"
        advice = ("Check the existing attempt and chain before any further action." if payload is not None
                  else "Check Portal availability, access and response format.")
        raise WizardError(f"Portal {method} {path} {detail}. {advice}")

    def attempt(self, identifier):
        identifier = attempt_id(identifier)
        response = self.request(f"wizard/attempts/{identifier}/")
        record = object_value(response.get("attempt", response), "Portal attempt")
        require(attempt_id(record.get("id")) == identifier, "Portal returned a different attempt ID")
        return record


def studio_client(account=None):
    require(studionet.id == CHAIN_ID and studionet.rpc_urls["default"]["http"] == [RPC_URL],
            "Installed SDK Studio configuration mismatch")
    client = GenLayerClient(deepcopy(studionet), account)
    # Bind both SDK calls and web3 calls to one bounded transport.
    provider = HTTPProvider(RPC_URL, request_kwargs={"timeout": 20, "allow_redirects": False},
                            exception_retry_configuration=None)
    client.provider = provider
    client.w3.provider = provider
    require(client.w3.eth.chain_id == CHAIN_ID, "RPC chain ID mismatch")
    client.initialize_consensus_smart_contract()
    return client


def portal_state(portal):
    wizard = portal.request("wizard/")
    chain = object_value(wizard.get("chain"), "Wizard chain")
    require(type(chain.get("chain_id")) is int and chain["chain_id"] == CHAIN_ID
            and chain.get("rpc_url") == RPC_URL
            and address_matches(chain.get("contract_address"), CONTRACT), "Portal chain configuration mismatch")
    user = object_value(wizard.get("user"), "Wizard user")
    require(type(wizard.get("is_active")) is bool and type(user.get("bounty_won")) is bool
            and type(user.get("attempts_left_today")) is int and user["attempts_left_today"] >= 0
            and "current_attempt" in user, "Invalid Wizard eligibility fields")
    trials = object_value(portal.request("trials/").get("user"), "Odyssey user")
    require("current_attempt" in trials, "Missing Odyssey current attempt status")
    return {
        "active": wizard["is_active"],
        "bounty_won": user["bounty_won"],
        "attempts_left_today": user["attempts_left_today"],
        "wizard_in_flight": user["current_attempt"] is not None,
        "odyssey_in_flight": trials["current_attempt"] is not None,
    }


def verify_portal_hash(attempt, expected):
    for field in ("tx_hash", "transaction_hash"):
        if attempt.get(field) not in (None, ""):
            require(tx_hash(attempt[field]) == expected, "Portal transaction hash mismatch")


def verify_finality(transaction, expected, contract=CONTRACT):
    transaction = object_value(transaction, "Studio transaction")
    require(tx_hash(transaction.get("hash")) == expected
            and address_matches(transaction.get("from_address"), WALLET)
            and address_matches(transaction.get("to_address"), contract), "Studio transaction identity mismatch")
    lifecycle = object_value(transaction.get("lifecycle"), "Studio lifecycle")
    require(lifecycle.get("state") == "finalized" and lifecycle.get("outcome") == "accepted"
            and transaction.get("txExecutionResultName") == "FINISHED_WITH_RETURN",
            "Studio transaction has no finalized successful execution")


def verify_wallet_nonce(client, expected):
    latest = client.w3.eth.get_transaction_count(WALLET, "latest")
    pending = client.w3.eth.get_transaction_count(WALLET, "pending")
    require(latest == pending == expected,
            "Studio wallet nonce differs from the recorded attempt. Reconcile intervening transactions.")


def inspect(portal, client, history):
    identity = object_value(portal.request("agents/me/").get("agent"), "Portal agent")
    require(str(identity.get("id")) == str(AGENT_ID)
            and address_matches(identity.get("address") or identity.get("wallet_address"), WALLET),
            "Portal agent or wallet mismatch")
    state = portal_state(portal)
    log("WIZARD_STATUS", **state)
    previous = history["attempts"][-1]
    prior = portal.attempt(previous["id"])
    require(prior.get("status") == previous["verdict"], "Portal verdict disagrees with recorded history")
    transaction = None
    if previous.get("tx"):
        digest = tx_hash(previous["tx"])
        verify_portal_hash(prior, digest)
        transaction = client.get_transaction(digest)
        verify_finality(transaction, digest, historical_contract(previous))
        log("WIZARD_HISTORY_VERIFIED", id=previous["id"], verdict=previous["verdict"], tx=digest)
    else:
        log("WIZARD_HISTORY_HASH_MISSING", id=previous["id"])
    if candidate_used(history, STRATEGY, ARGUMENT) or previous["id"] != REVIEWED_AFTER:
        log("WIZARD_REVIEW_REQUIRED", reason="Candidate already used or reviewed against a different attempt")
        return None
    eligible = (transaction is not None and previous["verdict"] == "kept"
                and not history["bounty_won"] and state["active"] and not state["bounty_won"]
                and state["attempts_left_today"] > 0 and not state["wizard_in_flight"]
                and not state["odyssey_in_flight"])
    if not eligible:
        return None
    nonce = transaction.get("nonce")
    require(type(nonce) is int and nonce >= 0, "Studio transaction nonce is invalid")
    verify_wallet_nonce(client, nonce + 1)
    return nonce + 1


def poll_verdict(portal, identifier, digest, *, checks=12, pause=time.sleep):
    for index in range(checks):
        attempt = portal.attempt(identifier)
        verify_portal_hash(attempt, digest)
        status = attempt.get("status")
        if status in {"kept", "given"}:
            return status
        if status not in PENDING_STATUSES:
            # Unknown or winning states require operator reconciliation of the verdict and credit.
            raise WizardError(f"Attempt {identifier} returned a status requiring manual reconciliation")
        if index + 1 < checks:
            pause(15)
    raise WizardError(f"Attempt {identifier} remains pending after polling. Reconcile it before retrying.")


def run_reviewed(portal, client, history, coordinator_factory=Coordinator):
    require((os.getenv("GITHUB_EVENT_NAME"), os.getenv("GITHUB_REF"), os.getenv("GITHUB_RUN_ATTEMPT"))
            == ("push", "refs/heads/main", "1"), "Reviewed execution requires a first-run push to main")
    require(DEPLOYMENT_WRITE_REVIEWED, "New deployment requires separate signing review")
    if DEC13_ACTIVE:
        require(authorized_today(), "Reviewed round expired")
        verify_deployment(client)
        require_bounty(portal)
    expected_nonce = inspect(portal, client, history)
    if expected_nonce is None:
        return
    key = os.getenv("GENLAYER_AGENT_WALLET_PRIVATE_KEY", "").strip()
    try:
        account = Account.from_key(key)
    except (ValueError, TypeError):
        raise WizardError("Missing or invalid Wizard wallet private key") from None
    require(address_matches(account.address, WALLET), "Signing wallet mismatch")
    require(client.w3.eth.get_balance(WALLET) > 0, "Wizard wallet balance is unavailable for fees")
    coordinator = coordinator_factory(f"wizard-reviewed:{REVIEWED_AFTER}:{STRATEGY}:{ARGUMENT}", nonce=expected_nonce)
    coordinator.begin()

    # There are no automatic retries after the reservation POST, even if its response is lost.
    identifier = digest = None
    stage = "reserve"
    try:
        response = portal.request("wizard/attempts/", {"request": ARGUMENT, "sender": account.address})
        attempt = object_value(response.get("attempt", response), "reserved attempt")
        identifier = attempt_id(attempt.get("id"))
        log("WIZARD_ATTEMPT", id=identifier, strategy=STRATEGY)
        require(int(identifier) > history["attempts"][-1]["id"], "Portal returned an already recorded or stale attempt")
        onchain_id = attempt.get("onchain_id")
        require(type(onchain_id) in (int, str) and str(onchain_id).strip(), "Missing on-chain attempt ID")
        require(address_matches(attempt.get("contract_address"), CONTRACT), "Attempt contract mismatch")
        chain = object_value(attempt.get("chain", {}), "reserved attempt chain")
        for chain_id in (attempt.get("chain_id"), chain.get("chain_id")):
            require(chain_id is None or str(chain_id) == str(CHAIN_ID), "Attempt chain mismatch")
        if "sender" in attempt:
            require(address_matches(attempt["sender"], WALLET), "Attempt sender mismatch")
        args = [str(onchain_id), ARGUMENT]
        stage = "fee_quote"
        quote = client.estimate_transaction_fees_for_write(
            address=CONTRACT, function_name="ask_for_coin", account=account, args=args, value=0)
        fee = quote.get("feeValue")
        require(type(fee) is int and 0 <= fee <= 10**17 and quote.get("distribution")
                and fee <= client.w3.eth.get_balance(WALLET), "Fee quote is missing or exceeds the existing cap and balance")
        stage = "signing_check"
        check = portal.attempt(identifier)
        require(check.get("status") == "signing" and str(check.get("onchain_id")) == str(onchain_id)
                and not check.get("tx_hash") and not check.get("transaction_hash"),
                "Attempt is not the current unsigned signing record")
        verify_wallet_nonce(client, expected_nonce)
        stage = "broadcast"
        coordinator.guard(client.provider, CHAIN_ID, quoted_fee=fee)
        sent = client.write_contract(address=CONTRACT, function_name="ask_for_coin", account=account,
                                     args=args, value=0, fees={"distribution": quote["distribution"], "feeValue": fee})
        digest = tx_hash("0x" + bytes(sent).hex() if isinstance(sent, (bytes, bytearray)) else sent)
        coordinator.request("associate", tx=digest)
        log("WIZARD_TX", id=identifier, tx=digest, fee_wei=fee)
        stage = "report_hash"
        portal.request(f"wizard/attempts/{identifier}/submit/", {"tx_hash": digest, "sender": account.address})
        stage = "finality"
        transaction = client.wait_for_transaction_receipt(digest, wait_until="finalized", retries=20,
                                                          interval=3000, full_transaction=True)
        verify_finality(transaction, digest)
        stage = "verdict"
        verdict = poll_verdict(portal, identifier, digest)
        coordinator.request("reconcile")
    # Any exception after the reservation can leave external state to reconcile.
    except Exception as error:  # noqa: BLE001
        log("WIZARD_RECONCILE_REQUIRED", stage=stage, id=identifier, tx=digest)
        reason = str(error) if isinstance(error, WizardError) else type(error).__name__
        raise WizardError(f"Wizard {stage} interrupted ({reason}). Reconcile this run before any further submission.") from None
    row={"id":int(identifier),"contract":CONTRACT,"verdict":verdict,"strategy":STRATEGY,"tx":digest,"fee_wei":str(fee),"source_run":os.getenv("GITHUB_RUN_ID"),"argument":ARGUMENT}
    log("WIZARD_HISTORY_REVIEW",**row)
    log("WIZARD_AFTER", **portal_state(portal))
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["inspect", "reviewed-push"])
    mode = parser.parse_args().mode
    try:
        history = read_history()
        portal = Portal(os.getenv("GENLAYER_PORTAL_API_KEY", "").strip())
        client = studio_client()
        if authorized_today():
            configure_dec13_round()
        if mode == "reviewed-push":
            require(DEC13_ACTIVE, "Only the explicitly reviewed December 13 round may run")
            run_round(portal,history)
        else:
            # Status is always collected, even when all earlier drafts are retired.
            verify_deployment(client)
            inspect(portal, client, history)
            state = portal_state(portal)
            if state["active"] and not state["bounty_won"] and state["attempts_left_today"] > 0 and not state["wizard_in_flight"]:
                require_coin(client)
                log("WIZARD_COIN_AVAILABLE", contract=CONTRACT)
            eligible = False
            if DEC13_ACTIVE and history["attempts"][-1]["id"] == ROUND_START and select_round_candidate(history):
                require_bounty(portal)
                eligible = inspect(portal, client, history) is not None
            log("WIZARD_WRITE_GATE", eligible=eligible, reason="date-scoped reviewed round" if DEC13_ACTIVE else "no active write review")
            if output := os.getenv("GITHUB_OUTPUT"):
                with open(output, "a", encoding="utf-8") as handle:
                    handle.write(f"eligible={str(eligible).lower()}\n")
    # Keep raw Portal, RPC and signing exceptions out of public Actions logs.
    except Exception as error:  # noqa: BLE001
        reason = str(error) if isinstance(error, WizardError) else type(error).__name__
        print(f"WIZARD_STOPPED {reason}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
