import unittest
from unittest.mock import Mock, patch
from scripts import wizard as w
from scripts.agent698 import wizard_daily as daily


class WizardDailyTests(unittest.TestCase):
    def setUp(self):
        self.history = w.read_history()
        self.portal = Mock()
        self.payloads = {
            "agents/me/":{"agent":{"id":698,"wallet_address":w.WALLET}},
            "wizard/":{"chain":{"chain_id":61999,"rpc_url":w.RPC_URL,"contract_address":w.CONTRACT},
                       "user":{"attempts_left_today":5,"bounty_won":False,"current_attempt":None},
                       "bounty":{"winners_count":20,"max_winners":21},"is_active":True},
        }
        self.portal.request.side_effect = self.payloads.__getitem__
        self.client = Mock()
        self.state = {"active":True,"attempts_left_today":5,"bounty_won":False,
                      "wizard_in_flight":False,"odyssey_in_flight":False}

    def test_eligible_is_review_only(self):
        with patch.object(w,"verify_deployment"), patch.object(w,"inspect"), \
             patch.object(w,"portal_state",return_value=self.state), patch.object(w,"require_coin") as coin:
            report=daily.snapshot(self.portal,self.history,lambda:self.client)
        self.assertEqual(report["state"],"eligible_for_review")
        self.assertEqual(report["writes"],0)
        self.assertFalse(report["automatic_signing"])
        self.assertEqual(report["history"]["kept_attempts"],14)
        coin.assert_called_once_with(self.client)
        self.assertTrue(all(len(c.args)==1 for c in self.portal.request.call_args_list))

    def test_contract_change_never_calls_rpc(self):
        self.payloads["wizard/"]["chain"]["contract_address"]="0x"+"a"*40
        factory=Mock()
        self.assertEqual(daily.snapshot(self.portal,self.history,factory)["state"],"deployment_review_required")
        factory.assert_not_called()

    def test_wrong_agent_stops_before_wizard_read(self):
        self.payloads["agents/me/"]["agent"]["id"]=2028
        with self.assertRaises(w.WizardError):
            daily.snapshot(self.portal,self.history)
        self.portal.request.assert_called_once_with("agents/me/")

    def test_stop_conditions(self):
        for state,expected in [
            ({"bounty_won":True},"bounty_won_verify_credit"),
            ({"wizard_in_flight":True},"reconcile_existing_attempt"),
            ({"odyssey_in_flight":True},"reconcile_existing_attempt"),
            ({"attempts_left_today":0},"wait_for_eligibility"),
        ]:
            with self.subTest(expected=expected), patch.object(w,"verify_deployment"), \
                 patch.object(w,"inspect"), patch.object(w,"portal_state",return_value=self.state|state), \
                 patch.object(w,"require_coin") as coin:
                self.assertEqual(daily.snapshot(self.portal,self.history,lambda:self.client)["state"],expected)
                coin.assert_not_called()


if __name__=="__main__":
    unittest.main()
