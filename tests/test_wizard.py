import contextlib
import copy
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import wizard

PUSH = {"GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1"}
NEW_HASH = "0x" + "ab" * 32


class WizardTests(unittest.TestCase):
    def setUp(self):
        self.history = wizard.read_history()
        # Historical signer test fixtures are pinned to the pre-round checkpoint.
        self.history["attempts"] = [row for row in self.history["attempts"] if row["id"] <= 31944]
        self.history["excluded_strategy_families"] = [family for family in self.history["excluded_strategy_families"] if family not in {name for name, _ in wizard.DEC13_CANDIDATES}]
        # Existing signer mechanics are tested with mocked I/O only.
        self.enterContext(patch.object(wizard, "DEPLOYMENT_WRITE_REVIEWED", True))
        self.portal = Mock()
        self.client = Mock()
        self.wizard_user = {"attempts_left_today": 1, "bounty_won": False, "current_attempt": None}
        self.odyssey_user = {"current_attempt": None}
        self.payloads = {
            "agents/me/": {"agent": {"id": wizard.AGENT_ID, "wallet_address": wizard.WALLET}},
            "wizard/": {
                "is_active": True, "user": self.wizard_user,
                "chain": {"chain_id": wizard.CHAIN_ID, "rpc_url": wizard.RPC_URL,
                          "contract_address": wizard.CONTRACT},
            },
            "trials/": {"user": self.odyssey_user},
        }
        self.portal.request.side_effect = self.payloads.__getitem__
        self.client.w3.eth.get_transaction_count.return_value = 9
        self.recorded = {"id": self.history["attempts"][-1]["id"], "status": "kept",
                         "tx_hash": self.history["attempts"][-1]["tx"]}
        self.portal.attempt.return_value = self.recorded
        self.client.get_transaction.return_value = self.transaction(self.recorded["tx_hash"])
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))

    def transaction(self, digest):
        return {"hash": digest, "from_address": wizard.WALLET, "to_address": wizard.CONTRACT if digest == NEW_HASH else wizard.LEGACY_CONTRACT,
                "lifecycle": {"state": "finalized", "outcome": "accepted"},
                "nonce": 8, "txExecutionResultName": "FINISHED_WITH_RETURN"}

    def previous_history(self):
        # Use the real pre-26152 records so the candidate gate can be exercised with mocked I/O.
        history = copy.deepcopy(self.history)
        history["attempts"] = [row for row in history["attempts"] if row["id"] <= wizard.REVIEWED_AFTER]
        history["excluded_strategy_families"].remove("stewardship")
        self.recorded.update(id=history["attempts"][-1]["id"], tx_hash=history["attempts"][-1]["tx"])
        self.client.get_transaction.return_value = self.transaction(self.recorded["tx_hash"])
        return history

    def round_fixture(self):
        history=copy.deepcopy(self.history)
        history["attempts"] = [row for row in history["attempts"] if row["id"] <= wizard.ROUND_START]
        return history

    def test_historical_contract_is_distinct_from_current_deployment(self):
        self.assertEqual(wizard.historical_contract(self.history["attempts"][-1]), wizard.LEGACY_CONTRACT)
        self.assertEqual(wizard.historical_contract({"id": 31945, "contract": wizard.CONTRACT}), wizard.CONTRACT)
        for row in ({"id": 31945}, {"id": 31945, "contract": wizard.WALLET}):
            with self.assertRaises(wizard.WizardError):
                wizard.historical_contract(row)
        self.assertNotEqual(wizard.CONTRACT.lower(), wizard.LEGACY_CONTRACT.lower())

    def test_current_deployment_pin_rejects_unreviewed_schema(self):
        import hashlib
        schema = {"methods": ["synthetic test schema"]}
        digest = hashlib.sha256(json.dumps(schema, sort_keys=True).encode()).hexdigest()
        self.client.provider.make_request.return_value = {"result": schema}
        with patch.object(wizard, "CONTRACT_SCHEMA_SHA256", digest):
            wizard.verify_deployment(self.client)
            self.client.provider.make_request.assert_called_once_with("gen_getContractSchema", [wizard.CONTRACT])
        with self.assertRaisesRegex(wizard.WizardError, "schema changed"):
            wizard.verify_deployment(self.client)

    def test_new_deployment_does_not_inherit_old_write_review(self):
        with patch.object(wizard, "DEPLOYMENT_WRITE_REVIEWED", False), patch.dict(wizard.os.environ, PUSH, clear=True):
            with self.assertRaisesRegex(wizard.WizardError, "separate signing review"):
                wizard.run_reviewed(self.portal, self.client, self.history)
        self.portal.request.assert_not_called()
        self.client.write_contract.assert_not_called()

    def test_future_unreviewed_portal_contract_stops(self):
        self.payloads["wizard/"]["chain"]["contract_address"] = wizard.LEGACY_CONTRACT
        with self.assertRaisesRegex(wizard.WizardError, "chain configuration mismatch"):
            wizard.portal_state(self.portal)

    def test_dec13_authorization_is_date_event_and_scope_bound(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        today = datetime(2026, 12, 13, 14, 36, tzinfo=ZoneInfo("Asia/Kolkata"))
        tomorrow = datetime(2026, 12, 14, 9, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        with patch.dict(wizard.os.environ, PUSH | {"WIZARD_DEC13_ROUND":"reviewed-31944"}, clear=True):
            self.assertTrue(wizard.authorized_today(today))
            self.assertFalse(wizard.authorized_today(tomorrow))
            with patch.dict(wizard.os.environ, {"GITHUB_EVENT_NAME":"schedule"}):
                self.assertFalse(wizard.authorized_today(today))
        with patch.dict(wizard.os.environ, PUSH, clear=True):
            self.assertFalse(wizard.authorized_today(today))

    def test_global_bounty_requires_known_remaining_slot(self):
        self.payloads["wizard/"]["bounty"] = {"max_winners":21,"winners_count":20}
        wizard.require_bounty(self.portal)
        for row in ({"max_winners":21,"winners_count":21}, {"max_winners":21,"winners_count":True}, {}):
            self.payloads["wizard/"]["bounty"] = row
            with self.assertRaises(wizard.WizardError):
                wizard.require_bounty(self.portal)

    def test_new_round_is_five_distinct_unused_arguments(self):
        history = self.history
        self.assertEqual(history["attempts"][-1]["id"],31944)
        self.assertEqual(len(wizard.DEC13_CANDIDATES),5)
        self.assertEqual(len({x[0] for x in wizard.DEC13_CANDIDATES}),5)
        for family, argument in wizard.DEC13_CANDIDATES:
            self.assertFalse(wizard.candidate_used(history,family,argument))
            self.assertTrue(1<=len(argument)<=1000)

    def test_dec13_round_respects_fresh_checks_and_five_limit(self):
        saved = (wizard.REVIEWED_AFTER,wizard.STRATEGY,wizard.ARGUMENT)
        self.addCleanup(lambda: setattr(wizard,"REVIEWED_AFTER",saved[0]))
        self.addCleanup(lambda: setattr(wizard,"STRATEGY",saved[1]))
        self.addCleanup(lambda: setattr(wizard,"ARGUMENT",saved[2]))
        def move(portal,client,history):
            return {"id":history["attempts"][-1]["id"]+1,"verdict":"kept","strategy":wizard.STRATEGY,"argument":wizard.ARGUMENT}
        with patch.multiple(wizard, DEC13_ACTIVE=False, DEPLOYMENT_WRITE_REVIEWED=False,
                            ROUND_START=wizard.ROUND_START, ROUND_MAX=wizard.ROUND_MAX, ROUND_CANDIDATES=wizard.ROUND_CANDIDATES), \
             patch.object(wizard,"authorized_today",return_value=True), \
             patch.object(wizard,"verify_deployment") as deployment, \
             patch.object(wizard,"require_bounty") as bounty, \
             patch.object(wizard,"require_coin") as coin, \
             patch.object(wizard,"run_reviewed",side_effect=move) as action:
            wizard.configure_dec13_round()
            pause=Mock()
            result=wizard.run_round(self.portal,self.history,client_factory=lambda:self.client,pause=pause)
            self.assertEqual(len(result["attempts"]),len(self.history["attempts"])+5)
            self.assertEqual(action.call_count,5)
            self.assertEqual(deployment.call_count,5)
            self.assertEqual(bounty.call_count,5)
            self.assertEqual(coin.call_count,5)
            self.assertEqual(pause.call_count,4)

    def test_all_dec13_receipts_retire_candidate_bank(self):
        history = wizard.read_history()
        self.assertEqual(history["attempts"][-1]["id"], 39594)
        self.assertEqual(len([row for row in history["attempts"] if row.get("source_run") == "49091105631"]), 5)
        self.assertEqual(wizard.historical_contract(history["attempts"][-1]), wizard.CONTRACT)
        for family, argument in wizard.DEC13_CANDIDATES:
            self.assertTrue(wizard.candidate_used(history, family, argument))

    def test_recorded_candidate_is_retired_and_status_only_uses_get(self):
        self.assertIsNone(wizard.inspect(self.portal, self.client, self.history))
        self.assertIn("WIZARD_HISTORY_VERIFIED", self.output.getvalue())
        self.assertEqual([call.args for call in self.portal.request.call_args_list],
                         [("agents/me/",), ("wizard/",), ("trials/",)])
        self.client.write_contract.assert_not_called()

    def test_current_reviewed_candidate_cannot_reserve_or_sign(self):
        with patch.dict(wizard.os.environ, PUSH, clear=True):
            wizard.run_reviewed(self.portal, self.client, self.history)
        self.assertTrue(all(len(call.args) == 1 for call in self.portal.request.call_args_list))
        self.client.w3.eth.get_balance.assert_not_called()
        self.client.write_contract.assert_not_called()

    def test_history_dedupes_legacy_family_and_normalized_argument(self):
        self.history["excluded_strategy_families"] = []
        self.assertTrue(wizard.candidate_used(self.history, " DIRECT  DISCRETIONARY Gift ", "new argument"))
        argument = self.history["attempts"][-1]["argument"].upper().replace(" ", "  ")
        self.assertTrue(wizard.candidate_used(self.history, "new family", argument))

    def test_history_rejects_nonmonotonic_ids_and_duplicate_hashes(self):
        for field in ("id", "tx"):
            history = copy.deepcopy(self.history)
            history["attempts"][-1][field] = history["attempts"][-2][field]
            with self.subTest(field=field), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "history.json"
                path.write_text(json.dumps(history), encoding="utf-8")
                with self.assertRaises(wizard.WizardError):
                    wizard.read_history(path)

    def test_history_mismatch_and_nonfinal_chain_are_failures(self):
        self.recorded["status"] = "submitted"
        with self.assertRaisesRegex(wizard.WizardError, "disagrees"):
            wizard.inspect(self.portal, self.client, self.history)
        self.recorded["status"] = "kept"
        self.client.get_transaction.return_value["lifecycle"]["state"] = "decided"
        with self.assertRaisesRegex(wizard.WizardError, "no finalized successful execution"):
            wizard.inspect(self.portal, self.client, self.history)

    def test_chain_rejects_wrong_target_and_failed_execution(self):
        for field, value in (("to_address", wizard.WALLET), ("txExecutionResultName", "ERROR")):
            with self.subTest(field=field), self.assertRaises(wizard.WizardError):
                wizard.verify_finality(self.transaction(NEW_HASH) | {field: value}, NEW_HASH)

    def test_exact_types_and_cross_mission_blocker(self):
        history = self.previous_history()
        self.odyssey_user["current_attempt"] = {"id": 1}
        self.assertIsNone(wizard.inspect(self.portal, self.client, history))
        self.wizard_user["attempts_left_today"] = True
        with self.assertRaisesRegex(wizard.WizardError, "eligibility fields"):
            wizard.inspect(self.portal, self.client, history)

    def test_stale_history_or_pending_wallet_transaction_blocks_reservation(self):
        history = self.previous_history()
        for nonces in ((10, 10), (9, 10)):
            self.client.w3.eth.get_transaction_count.side_effect = nonces
            with (
                self.subTest(nonces=nonces),
                patch.dict(wizard.os.environ, PUSH, clear=True),
                self.assertRaisesRegex(wizard.WizardError, "nonce differs"),
            ):
                wizard.run_reviewed(self.portal, self.client, history)
        self.assertTrue(all(len(call.args) == 1 for call in self.portal.request.call_args_list))
        self.client.write_contract.assert_not_called()

    def test_schedule_and_rerun_cannot_enter_reviewed_path(self):
        for values in ({"GITHUB_EVENT_NAME": "schedule"}, {"GITHUB_RUN_ATTEMPT": "2"}):
            with (
                self.subTest(values=values),
                patch.dict(wizard.os.environ, PUSH | values, clear=True),
                self.assertRaisesRegex(wizard.WizardError, "first-run push"),
            ):
                wizard.run_reviewed(self.portal, self.client, self.history)
        self.portal.request.assert_not_called()

    def test_given_verdict_is_not_silently_treated_as_kept(self):
        self.portal.attempt.return_value={"status":"given","tx_hash":NEW_HASH}
        self.assertEqual(wizard.poll_verdict(self.portal,"7",NEW_HASH,checks=1,pause=Mock()),"given")

    def test_bounded_round_switches_only_after_finalized_kept(self):
        saved=(wizard.REVIEWED_AFTER,wizard.STRATEGY,wizard.ARGUMENT)
        self.addCleanup(lambda: setattr(wizard,"REVIEWED_AFTER",saved[0]))
        self.addCleanup(lambda: setattr(wizard,"STRATEGY",saved[1]))
        self.addCleanup(lambda: setattr(wizard,"ARGUMENT",saved[2]))
        strategies=[]
        def move(portal,client,history):
            strategies.append(wizard.STRATEGY)
            return {"id":history["attempts"][-1]["id"]+1,"verdict":"kept","strategy":wizard.STRATEGY,"argument":wizard.ARGUMENT}
        pause=Mock()
        with patch.object(wizard,"require_coin"),patch.object(wizard,"run_reviewed",side_effect=move):
            history=wizard.run_round(self.portal,self.round_fixture(),client_factory=lambda:self.client,pause=pause)
        self.assertEqual(len(strategies),wizard.ROUND_MAX)
        self.assertEqual(len(set(strategies)),wizard.ROUND_MAX)
        self.assertEqual(pause.call_count,wizard.ROUND_MAX-1)
        self.assertEqual(len(history["attempts"]),len(self.round_fixture()["attempts"])+wizard.ROUND_MAX)

    def test_round_stops_after_given_or_ambiguous_action(self):
        saved=(wizard.REVIEWED_AFTER,wizard.STRATEGY,wizard.ARGUMENT)
        self.addCleanup(lambda: setattr(wizard,"REVIEWED_AFTER",saved[0]))
        self.addCleanup(lambda: setattr(wizard,"STRATEGY",saved[1]))
        self.addCleanup(lambda: setattr(wizard,"ARGUMENT",saved[2]))
        row={"id":26153,"verdict":"given","strategy":"debt cycle","argument":"test"}
        pause=Mock()
        with patch.object(wizard,"require_coin"),patch.object(wizard,"run_reviewed",return_value=row) as action:
            wizard.run_round(self.portal,self.round_fixture(),client_factory=lambda:self.client,pause=pause)
        action.assert_called_once()
        pause.assert_not_called()
        with patch.object(wizard,"require_coin"),patch.object(wizard,"run_reviewed",side_effect=wizard.WizardError("ambiguous")) as action:
            with self.assertRaises(wizard.WizardError):
                wizard.run_round(self.portal,self.round_fixture(),client_factory=lambda:self.client,pause=pause)
        action.assert_called_once()

    def test_pending_unknown_and_wrong_hash_are_not_success(self):
        for status, digest, pattern in (("submitted", NEW_HASH, "remains pending"),
                                        ("unexpected", NEW_HASH, "manual reconciliation"),
                                        ("kept", self.recorded["tx_hash"], "hash mismatch")):
            self.portal.attempt.return_value = {"id": 7, "status": status, "tx_hash": digest}
            with self.subTest(status=status), self.assertRaisesRegex(wizard.WizardError, pattern):
                wizard.poll_verdict(self.portal, "7", NEW_HASH, checks=2, pause=Mock())

    def test_ambiguous_portal_errors_are_single_call_and_redacted(self):
        for error in (TimeoutError("private details"),
                      urllib.error.HTTPError("https://test.invalid", 409, "private details", {}, None)):
            opener = Mock()
            opener.open.side_effect = error
            portal = wizard.Portal("synthetic-token", opener=opener)
            with self.subTest(error=type(error)), self.assertRaises(wizard.WizardError) as raised:
                portal.request("wizard/attempts/", {"request": "synthetic"})
            opener.open.assert_called_once()
            self.assertNotIn("private details", str(raised.exception))
            self.assertNotIn("synthetic-token", str(raised.exception))

    def test_portal_attempt_endpoint_checks_returned_id(self):
        opener = Mock()
        opener.open.return_value = io.StringIO('{"attempt": {"id": 8, "status": "kept"}}')
        portal = wizard.Portal("synthetic-token", opener=opener)
        with self.assertRaisesRegex(wizard.WizardError, "different attempt ID"):
            portal.attempt(7)
        request = opener.open.call_args.args[0]
        self.assertEqual((request.get_method(), request.full_url), ("GET", wizard.PORTAL_URL + "wizard/attempts/7/"))

    def test_accepted_mock_run_checks_finality_and_emits_history_evidence(self):
        self.run_mocked_attempt()
        self.client.write_contract.assert_called_once()
        self.client.wait_for_transaction_receipt.assert_called_once_with(
            NEW_HASH, wait_until="finalized", retries=20, interval=3000, full_transaction=True)
        self.assertIn("WIZARD_HISTORY_REVIEW", self.output.getvalue())

    def test_uncertain_mock_broadcast_is_not_repeated_or_reported(self):
        self.client.write_contract.side_effect = TimeoutError("private details")
        with self.assertRaisesRegex(wizard.WizardError, "broadcast interrupted"):
            self.run_mocked_attempt()
        self.client.write_contract.assert_called_once()
        posts = [call.args[0] for call in self.portal.request.call_args_list if len(call.args) == 2]
        self.assertEqual(posts, ["wizard/attempts/"])
        self.assertIn("WIZARD_RECONCILE_REQUIRED", self.output.getvalue())
        self.assertNotIn("private details", self.output.getvalue())

    def test_fee_over_cap_blocks_broadcast(self):
        with self.assertRaisesRegex(wizard.WizardError, "fee_quote interrupted"):
            self.run_mocked_attempt(fee=10**17 + 1)
        self.client.write_contract.assert_not_called()

    def test_nonce_change_after_reservation_blocks_broadcast(self):
        self.client.w3.eth.get_transaction_count.side_effect = [9, 9, 9, 10]
        with self.assertRaisesRegex(wizard.WizardError, "signing_check interrupted"):
            self.run_mocked_attempt()
        self.client.write_contract.assert_not_called()

    def run_mocked_attempt(self, fee=5):
        history = self.previous_history()
        reserved = {"id": 26153, "status": "signing", "onchain_id": "fixture", "contract_address": wizard.CONTRACT}
        self.portal.attempt.side_effect = [self.recorded, reserved, {"status": "kept", "tx_hash": NEW_HASH}]
        self.payloads.update({"wizard/attempts/": {"attempt": reserved}, "wizard/attempts/26153/submit/": {}})
        self.portal.request.side_effect = lambda path, payload=None: self.payloads[path]
        self.client.estimate_transaction_fees_for_write.return_value = {"feeValue": fee, "distribution": {"test": True}}
        self.client.w3.eth.get_balance.return_value = 20
        self.client.write_contract.return_value = bytes.fromhex(NEW_HASH[2:])
        self.client.wait_for_transaction_receipt.return_value = self.transaction(NEW_HASH)
        with patch.dict(wizard.os.environ, PUSH, clear=True), patch.object(wizard.Account, "from_key") as account:
            account.return_value.address = wizard.WALLET
            wizard.run_reviewed(self.portal, self.client, history, coordinator_factory=Mock())


if __name__ == "__main__":
    unittest.main()
