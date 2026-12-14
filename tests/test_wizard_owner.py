import unittest
from unittest.mock import Mock, patch

from scripts import wizard as w
from scripts.agent698 import account_audit, missions, routine, wizard_owner as owner


class OwnerReviewTests(unittest.TestCase):
    def setUp(self):
        self.history = w.read_history()
        self.profile = {"agent":{"id":698,"wallet_address":w.WALLET,"linked":True},
                        "tasks":[{"key":"wizard","done":True}], "locked_tasks":[], "receipts":[]}
        self.live = {"user":{"quota_scope":"account","attempts_left_today":3,"current_attempt":None,
                             "bounty_won":False},"bounty":{"winners_count":20,"max_winners":21},
                     "is_active":True,"chain":{"chain_id":61999,"contract_address":w.CONTRACT,"rpc_url":w.RPC_URL}}
        self.other = {"user":{"current_attempt":None}}
        self.portal = Mock()
        self.portal.request.side_effect = lambda path: {"agents/me/":self.profile, "wizard/":self.live,
                                                       "trials/":self.other}[path]
        last = self.history["attempts"][-1]["id"]
        self.report = {"state":"eligible_for_review", "latest_receipt_verified":True, "attempts_left":3,
                       "coin_available":True, "contract":w.CONTRACT, "history":{"given_attempts":0},
                       "latest_recorded_attempt":last}
        self.entry = {"argument":"Local fixture only","family":"placeholder","original":True,
                      "owner_approved":True,"after_attempt":last,"reviewed":True,"contract":w.CONTRACT}
        self.enterContext(patch.object(owner.wizard_daily, "snapshot", return_value=self.report))

    def moves(self, *entries):
        return owner.approved_moves(self.portal, self.history, {"agent":698,"entries":list(entries)})

    def test_only_owner_approved_original_text_once(self):
        self.assertEqual(self.moves(), [])
        for field in ("original", "owner_approved", "reviewed"):
            self.assertEqual(self.moves(self.entry | {field: False}), [])
        self.assertEqual(self.moves(self.entry, self.entry), ["Local fixture only"])
        self.assertEqual(self.moves(self.entry | {"after_attempt":1}), [])
        self.assertTrue(all(len(c.args)==1 and not c.kwargs for c in self.portal.request.call_args_list))

    def test_uncertain_scope_reset_quota_and_shared_attempt(self):
        for scope, left in ((None,5), ("agent",5), ("account",0), ("account",4)):
            self.live["user"].update(quota_scope=scope, attempts_left_today=left)
            with self.assertRaises(w.WizardError):
                self.moves(self.entry)
        self.live["user"].update(attempts_left_today=3)
        self.other["user"]["current_attempt"] = {"id": 44}
        with self.assertRaises(w.WizardError):
            self.moves(self.entry)
        self.assertIsNone(routine.account_quota({"attempts_left_today":5}))

    def test_reconcile_matches_attempt_transaction_and_receipt(self):
        tx = "0x"+"15"*32
        self.portal.attempt.return_value = {"id":77,"tx_hash":tx,"status":"kept"}
        client = Mock()
        client.get_transaction.return_value = {"hash":tx,"from_address":w.WALLET,"to_address":w.CONTRACT,
            "lifecycle":{"state":"finalized","outcome":"accepted"}, "txExecutionResultName":"FINISHED_WITH_RETURN"}
        receipt = {"task_key":"wizard","attempt_id":77,"receipt_id":3,"status":"verified",
                   "credited_glp":50,"pending_glp":0,"tx_hash":tx}
        self.profile["receipts"] = [receipt | {"attempt_id":76}]
        self.assertIsNone(owner.reconcile(self.portal, 77, lambda:client)["credited_glp"])
        for change in ({"tx_hash":None}, {"transaction_hash":"0x"+"14"*32}, {"receipt_id":""}):
            self.profile["receipts"] = [receipt | change]
            with self.assertRaises(w.WizardError):
                owner.reconcile(self.portal, 77, lambda:client)
        self.profile["receipts"] = [receipt | {"pending_glp":50, "status":"pending"}]
        result = owner.reconcile(self.portal, 77, lambda:client)
        self.assertIsNone(result["credited_glp"])
        self.assertEqual(result["pending_glp"], 50)
        self.profile["receipts"] = [receipt, dict(receipt)]
        result = owner.reconcile(self.portal, 77, lambda:client)
        self.assertEqual((result["receipt_id"], result["credited_glp"]), ("3", 50))
        self.profile["receipts"].append(receipt | {"credited_glp":51})
        with self.assertRaises(w.WizardError):
            owner.reconcile(self.portal, 77, lambda:client)
        self.portal.attempt.return_value.update(id=78)
        with self.assertRaises(w.WizardError):
            owner.reconcile(self.portal, 77, lambda:client)
        self.portal.attempt.return_value.update(id=77,status="submitted")
        self.assertEqual(owner.reconcile(self.portal, 77, lambda:client)["state"],"pending")
        self.assertTrue(all(len(c.args)==1 for c in self.portal.request.call_args_list))

    def test_argue_history_separate_from_latest_status(self):
        self.profile["tasks"] = [{"key":"argue-fun"}]
        run = {"status":"verified","reward_glp":150,"tx_hash":missions.ARGUE_PROOFS[0][0]}
        read = {"agents/me/":self.profile,"agents/tasks/argue-fun/":{"key":"argue-fun","run":run}}
        self.assertEqual(account_audit.audit(read.__getitem__)["argue"]["credited_glp"],150)
        for bad in ({"credited_glp":0},{"pending_glp":150},{"tx_hash":"0x"+"22"*32},{"status":"rejected"}):
            read["agents/tasks/argue-fun/"]["run"] = run | bad
            result = account_audit.audit(read.__getitem__)["argue"]
            self.assertIsNone(result["credited_glp"])
            self.assertEqual(result["historical_verification"]["credited_glp"], 150)
