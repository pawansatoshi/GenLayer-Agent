import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from eth_account import Account

from scripts.agent698 import coordination, missions, planner


class JournalGuardTests(unittest.TestCase):
    def test_signed_envelope_is_bound_to_reserved_nonce_chain_and_sender(self):
        # Disposable local fixture. No network and no production wallet material.
        account = Account.create()
        transaction = {"nonce": 3, "chainId": 61999, "to":"0x000000000000000000000000000000000000dEaD",
                       "gas":21000, "gasPrice":1, "value":0}
        signed = account.sign_transaction(transaction)
        raw = "0x" + signed.raw_transaction.hex()
        with patch.object(coordination,"WALLET",account.address.lower()):
            self.assertEqual(coordination.verify_envelope(raw,61999,3),"0x"+signed.hash.hex())
            for network, count in ((8453,3),(61999,4)):
                with self.subTest(network=network, count=count), self.assertRaises(coordination.CoordinationError):
                    coordination.verify_envelope(raw,network,count)
        with self.assertRaises(coordination.CoordinationError):
            coordination.verify_envelope(raw,61999,3)

    def test_coordinator_write_failure_prevents_network_send(self):
        managed=coordination.Coordinator("test",nonce=4)
        original=Mock()
        provider=SimpleNamespace(make_request=original)
        with patch.object(coordination,"verify_envelope",return_value="0x"+"11"*32), \
                patch.object(managed,"request",side_effect=coordination.CoordinationError("unavailable")):
            managed.guard(provider,61999)
            with self.assertRaises(coordination.CoordinationError):
                provider.make_request("eth_sendRawTransaction",["fixture"])
            original.assert_not_called()


class PlanningTests(unittest.TestCase):
    def test_real_wizard_history_prevents_repeating_stewardship(self):
        metrics=planner.history_metrics()
        self.assertEqual(metrics["kept_attempts"],5)
        self.assertEqual(metrics["repeated_failed_family_attempts"],1)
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


if __name__ == "__main__":
    unittest.main()
