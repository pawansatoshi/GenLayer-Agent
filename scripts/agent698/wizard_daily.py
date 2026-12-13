"""Daily Wizard read-only status and evidence journal; never reserves or signs."""
import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts import wizard as w
from .planner import wizard_learning


def snapshot(portal, history, client_factory=w.studio_client):
    identity = w.object_value(portal.request("agents/me/").get("agent"), "Portal agent")
    w.require(str(identity.get("id")) == str(w.AGENT_ID)
              and w.address_matches(identity.get("address") or identity.get("wallet_address"), w.WALLET),
              "Portal agent or wallet mismatch")
    live = w.object_value(portal.request("wizard/"), "Wizard")
    chain = w.object_value(live.get("chain"), "Wizard chain")
    user = w.object_value(live.get("user"), "Wizard user")
    bounty = w.object_value(live.get("bounty"), "Wizard bounty")
    address = chain.get("contract_address")
    w.require(type(chain.get("chain_id")) is int and chain["chain_id"] == w.CHAIN_ID
              and chain.get("rpc_url") == w.RPC_URL and isinstance(address, str)
              and w.re.fullmatch(r"0x[0-9a-fA-F]{40}", address), "Unexpected Studio configuration")
    left = user.get("attempts_left_today")
    count, maximum = bounty.get("winners_count"), bounty.get("max_winners")
    w.require(type(left) is int and left >= 0 and type(live.get("is_active")) is bool
              and type(user.get("bounty_won")) is bool and "current_attempt" in user
              and type(count) is int and type(maximum) is int and 0 <= count <= maximum,
              "Unknown Wizard eligibility or bounty schema")
    report = {
        "date_ist": datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat(),
        "agent": w.AGENT_ID, "contract": address, "active": live["is_active"],
        "attempts_left": left, "bounty_won": user["bounty_won"],
        "global_slots_left": maximum-count, "wizard_in_flight": user["current_attempt"] is not None,
        "history": wizard_learning(history), "latest_recorded_attempt": history["attempts"][-1]["id"],
        "writes": 0, "automatic_signing": False,
    }
    if not w.address_matches(address, w.CONTRACT):
        return report | {"state": "deployment_review_required"}
    client = client_factory()
    w.verify_deployment(client)
    w.inspect(portal, client, history)
    state = w.portal_state(portal)
    report.update({"attempts_left": state["attempts_left_today"], "active": state["active"],
                   "bounty_won": state["bounty_won"], "wizard_in_flight": state["wizard_in_flight"],
                   "odyssey_in_flight": state["odyssey_in_flight"], "latest_receipt_verified": True})
    if state["bounty_won"]:
        return report | {"state": "bounty_won_verify_credit"}
    if state["wizard_in_flight"] or state["odyssey_in_flight"]:
        return report | {"state": "reconcile_existing_attempt"}
    if count == maximum:
        return report | {"state": "bounty_closed"}
    if not state["active"] or not state["attempts_left_today"]:
        return report | {"state": "wait_for_eligibility"}
    w.require_coin(client)
    return report | {"state": "eligible_for_review", "coin_available": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = snapshot(w.Portal(os.environ.get("GENLAYER_PORTAL_API_KEY", "").strip()), w.read_history())
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n", encoding="utf-8")
        print("WIZARD_DAILY", json.dumps(report, sort_keys=True), flush=True)
    except Exception as error:
        reason = str(error) if isinstance(error, w.WizardError) else type(error).__name__
        raise SystemExit("Daily Wizard read failed: "+reason) from None


if __name__ == "__main__":
    main()
