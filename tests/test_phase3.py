import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from eth_account import Account
from requests import Timeout
from web3 import HTTPProvider

from scripts.agent698 import coordination, missions, monitor, planner, sources
from scripts.agent698.ledger import Ledger


class JournalGuardTests(unittest.TestCase):
    def test_signed_envelope_is_bound_to_reserved_nonce_chain_and_sender(self):
        # Disposable local fixture. No network and no production wallet material.
        account = Account.create()
        transaction = {"nonce": 3, "chainId": 61999, "to":"0x000000000000000000000000000000000000dEaD",
                       "gas":21000, "gasPrice":1, "value":0}
        signed = account.sign_transaction(transaction)
        raw = "0x" + signed.raw_transaction.hex()
        with patch.object(coordination,"WALLET",account.address.lower()):
            self.assertEqual(coordination.verify_envelope(raw,61999,3,quoted_fee=0),"0x"+signed.hash.hex())
            for network, count in ((8453,3),(61999,4)):
                with self.subTest(network=network, count=count), self.assertRaises(coordination.CoordinationError):
                    coordination.verify_envelope(raw,network,count,quoted_fee=0)
        with self.assertRaises(coordination.CoordinationError):
            coordination.verify_envelope(raw,61999,3,quoted_fee=0)

    def test_raw_deposit_and_gas_must_fit_the_fee_limit(self):
        account = Account.create()
        transaction = {"nonce":3,"chainId":61999,"to":"0x000000000000000000000000000000000000dEaD",
                       "gas":21000,"gasPrice":1,"value":coordination.MAX_TRANSACTION_WEI}
        with patch.object(coordination,"WALLET",account.address.lower()):
            for quote in (transaction["value"], 0):
                signed = account.sign_transaction(transaction)
                with self.assertRaises(coordination.CoordinationError):
                    coordination.verify_envelope(signed.raw_transaction,61999,3,quoted_fee=quote)
            transaction["gasPrice"] = 0
            signed = account.sign_transaction(transaction)
            self.assertEqual(coordination.verify_envelope(signed.raw_transaction,61999,3,quoted_fee=transaction["value"]),
                             "0x"+signed.hash.hex())

    def test_native_web3_timeout_does_not_resend_broadcast(self):
        provider = HTTPProvider("https://example.invalid")
        managed = coordination.Coordinator("test",nonce=4)
        with patch.object(coordination,"verify_envelope",return_value="0x"+"11"*32), \
                patch.object(managed,"request") as record, \
                patch.object(provider._request_session_manager,"make_post_request",side_effect=Timeout) as send:
            managed.guard(provider,61999,quoted_fee=0)
            with self.assertRaises(Timeout):
                provider.make_request("eth_sendRawTransaction",["fixture"])
            send.assert_called_once()
            record.assert_called_once()

    def test_coordinator_write_failure_prevents_network_send(self):
        managed=coordination.Coordinator("test",nonce=4)
        original=Mock()
        provider=SimpleNamespace(make_request=original)
        with patch.object(coordination,"verify_envelope",return_value="0x"+"11"*32), \
                patch.object(managed,"request",side_effect=coordination.CoordinationError("unavailable")):
            managed.guard(provider,61999,quoted_fee=0)
            with self.assertRaises(coordination.CoordinationError):
                provider.make_request("eth_sendRawTransaction",["fixture"])
            original.assert_not_called()


class PlanningTests(unittest.TestCase):
    def test_real_wizard_history_prevents_repeating_stewardship(self):
        metrics=planner.history_metrics()
        self.assertEqual(metrics["kept_attempts"],14)
        self.assertEqual(metrics["repeated_failed_family_attempts"],1)
        self.assertEqual(metrics["verified_primary_spend_wei"],"317796000003292")
        self.assertEqual(metrics["fee_records"],4)
        self.assertIn("stewardship",metrics["excluded_families"])
        observation=missions.Observation("eligible_for_review","review_wizard_candidate",1)
        self.assertEqual(planner.plan("wizard",observation,"unverified",False,True,False,metrics),"review_new_candidate")
        self.assertEqual(planner.plan("wizard",observation,"unverified",False,False,False,metrics),"preserve_wizard_attempt")

    def test_free_existing_taskmarket_proof_requires_award_identity_no_prior_run_and_lock(self):
        entry={"key":planner.TASKMARKET,"proof":"taskmarket_purchase","done":False}
        profile={"agent":{"id":698,"address":coordination.WALLET},"tasks":[entry]}
        before={"key":planner.TASKMARKET,"done":False}
        source=Mock(side_effect=[profile,before,before,{"done":True}])
        submit=Mock()
        coordinator=Mock()
        verified=missions.Observation("settlement_verified","review","0x"+"12"*32)
        self.assertEqual(planner.verify_existing_taskmarket(source,submit,verified,coordinator_factory=coordinator),"portal_acknowledged")
        submit.assert_called_once_with()
        self.assertEqual(coordinator.return_value.request.call_args_list,[call("reserve"),call("intent")])
        coordinator.return_value.complete.assert_called_once()
        before["run"]={"status":"pending"}
        source=Mock(side_effect=[profile,before])
        submit.reset_mock()
        self.assertEqual(planner.verify_existing_taskmarket(source,submit,verified,coordinator_factory=coordinator),"review_portal_state")
        self.assertEqual(planner.verify_existing_taskmarket(source,submit,missions.Observation("awaiting_award","wait")),"ineligible")
        submit.assert_not_called()

    def test_unknown_purchase_type_and_unexpected_partner_states_remain_gated(self):
        entry={"key":planner.TASKMARKET,"proof":"reported","done":False}
        profile={"agent":{"id":698,"address":coordination.WALLET},"tasks":[entry]}
        verified=missions.Observation("settlement_verified","review","0x"+"12"*32)
        source=Mock(return_value=profile)
        submit=Mock()
        coordinator=Mock()
        self.assertEqual(planner.verify_existing_taskmarket(source,submit,verified,coordinator_factory=coordinator),"review_portal_state")
        for state in ({"status":"pending"},{"credited_glp":300},{"verified_runs":[{}]},{"proof":"reported"},{"done":None}):
            self.assertFalse(planner.proof_available({"key":planner.TASKMARKET,"done":False,**state}))
        coordinator.assert_not_called()
        submit.assert_not_called()

    def test_unacknowledged_proof_keeps_lock_for_recovery(self):
        before={"key":planner.TASKMARKET,"proof":"taskmarket_purchase","done":False,"status":"ready"}
        profile={"agent":{"id":698,"address":coordination.WALLET},"tasks":[before]}
        source=Mock(side_effect=[profile,before,before,before])
        coordinator=Mock()
        result=planner.verify_existing_taskmarket(source,Mock(),missions.Observation("settlement_verified","review","0x"+"12"*32),
                                                 coordinator_factory=coordinator)
        self.assertEqual(result,"reconcile_existing_operation")
        coordinator.return_value.complete.assert_not_called()

    def test_monitor_restart_preserves_real_run_denominators(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "ledger.sqlite3"
            result = {"wizard":{"state":"read_failed"},"taskmarket":{"state":"settlement_verified","execution":"portal_acknowledged"}}
            Ledger(path).record_run("101","schedule",result,"confirmed")
            restored = Ledger(path)
            restored.record_run("101","schedule",result,"confirmed")
            restored.record_run("102","workflow_dispatch",{},"idle")
            metrics = restored.metrics()["by_trigger"]
            self.assertEqual(metrics["schedule"],{"runs":1,"mission_reads":2,"failed_reads":1,"report_checks":1,
                                                  "acknowledged_reports":1,"prior_proof_blocks":0,"reconciled_locks":1})
            self.assertEqual(metrics["workflow_dispatch"]["runs"],1)

    def test_live_taskmarket_receipt_shape_is_attributed_without_guessing_other_attempts(self):
        row = {"attempt_id":507,"status":"verified","credited_glp":300,"pending_glp":0}
        profile = {"receipts":[row]}
        self.assertEqual(missions.receipt_credit(profile,planner.TASKMARKET),[(507,"verified",300,0,None)])
        self.assertFalse(missions.receipt_credit(profile,"pnp-ethpq"))
        row["credited_glp"] = 150
        self.assertFalse(missions.receipt_credit(profile,planner.TASKMARKET))

    def test_taskmarket_prior_proof_is_counted_when_no_execution_is_needed(self):
        profile = {"agent":{"id":698,"address":coordination.WALLET},
                   "tasks":[{"key":planner.TASKMARKET,"done":True}]}
        verified = missions.Observation("settlement_verified","review","0x"+"12"*32)
        submit = Mock()
        with TemporaryDirectory() as temp:
            journal = Ledger(Path(temp) / "ledger.sqlite3")
            observed = monitor.collect(Mock(return_value=profile),journal,{planner.TASKMARKET:lambda: verified},submit=submit)
            journal.record_run("101","schedule",observed,"idle")
            counts = journal.metrics()["by_trigger"]["schedule"]
            self.assertEqual((counts["report_checks"], counts["prior_proof_blocks"]), (0, 1))
        submit.assert_not_called()

    def test_argue_review_caches_pending_and_requires_verified_credit_for_the_matching_hash(self):
        key = "argue-fun"
        digest = missions.ARGUE_PROOFS[0][0]
        profile = {"agent": {"id": 698, "address": coordination.WALLET}, "tasks": [{"key": key, "reward_glp": 150}]}
        status = {"key": key, "run": {"status": "pending", "reward_glp": 0, "tx_hash": digest}}
        read = Mock(side_effect=lambda path: {"agents/me/": profile, "agents/tasks/argue-fun/": status}[path])
        partners = {key: lambda: missions.Observation("existing_proof_verified", "reconcile_existing_portal_receipt", [digest])}
        with TemporaryDirectory() as temp:
            path = Path(temp) / "ledger.sqlite3"
            first = monitor.collect(read, Ledger(path), partners)[key]
            self.assertEqual((first["reward"], first["next"]), ("pending_verification", "wait_for_existing_credit"))
            self.assertNotIn("credited_glp", first)
            status["run"].update(status="verified", reward_glp=150)
            reopened = Ledger(path)
            cached = monitor.collect(read, reopened, partners)[key]
            self.assertEqual(cached["portal_review"], "pending")
            self.assertEqual(cached["portal_review_checked_at"], first["portal_review_checked_at"])
            self.assertFalse(cached["new_evidence"])
            self.assertEqual(read.call_args_list.count(call("agents/tasks/argue-fun/")), 1)
            with reopened.connection() as db:
                db.execute("UPDATE portal_proof_reviews SET checked_at='2000-01-01T00:00:00+00:00'")
            credited = monitor.collect(read, reopened, partners)[key]
            self.assertEqual((credited["reward"], credited["credited_glp"], credited["next"]), ("credited", 150, "monitor_only"))
            self.assertTrue(credited["new_evidence"])
            with reopened.connection() as db:
                db.execute("UPDATE portal_proof_reviews SET checked_at='2000-01-01T00:00:00+00:00'")
            status["run"]["tx_hash"] = "0x" + "ab" * 32
            mismatch = monitor.collect(read, reopened, partners)[key]
            self.assertEqual(mismatch["reward"], "unverified")
            self.assertNotIn("credited_glp", mismatch)

    def test_transient_reads_retry_once_but_side_effects_and_denial_do_not(self):
        with patch.object(sources,"_reply",side_effect=[sources.SourceError("timeout",transient=True),{}]) as transport, \
                patch.object(sources.time,"sleep"):
            self.assertEqual(sources.portal("fixture","agents/me/"),{})
            self.assertEqual(transport.call_count,2)
        for call_source, error in ((lambda:sources.portal("fixture","agents/me/"),sources.SourceError("denied")),
                                   (lambda:sources.submit_existing_taskmarket("fixture"),sources.SourceError("timeout",transient=True))):
            with patch.object(sources,"_reply",side_effect=error) as transport, self.assertRaises(sources.SourceError):
                call_source()
            transport.assert_called_once()


if __name__ == "__main__":
    unittest.main()
