import unittest
from unittest.mock import Mock

from scripts.agent698 import account_audit, missions


def studio(left=5, won=False, current=None, active=True, count=20):
    return {
        "chain": {"chain_id": 61999, "rpc_url": "https://studio.genlayer.com/api",
                  "contract_address": missions.REVIEWED_WIZARD_CONTRACT},
        "user": {"attempts_left_today": left, "bounty_won": won, "current_attempt": current},
        "is_active": active, "bounty": {"winners_count": count, "max_winners": 21},
    }


def receipt(identifier=1, amount=150, pending=0, status="verified", digest=None):
    return {"receipt_id": identifier, "task_key": "argue-fun", "status": status,
            "credited_glp": amount, "pending_glp": pending,
            "tx_hash": digest or missions.ARGUE_PROOFS[0][0]}


class AccountAuditTests(unittest.TestCase):
    def test_wizard_review_only(self):
        result = account_audit.wizard_audit(studio(), {"user": {"current_attempt": None}})
        self.assertTrue(result["review_allowed"])
        self.assertFalse(result["write_authorized"])

    def test_wizard_stop_conditions(self):
        for state in (studio(left=0), studio(won=True), studio(current={}),
                      studio(active=False), studio(count=21)):
            with self.subTest(state=state):
                self.assertFalse(account_audit.wizard_audit(
                    state, {"user": {"current_attempt": None}})["review_allowed"])
        self.assertFalse(account_audit.wizard_audit(
            studio(), {"user": {"current_attempt": {}}})["review_allowed"])

    def test_quota_reset_observed_not_assumed(self):
        other = {"user": {"current_attempt": None}}
        exhausted = account_audit.wizard_audit(studio(left=0), other)
        self.assertEqual(exhausted["state"], "quota_exhausted")
        self.assertFalse(exhausted["review_allowed"])
        available = account_audit.wizard_audit(studio(left=5), other)
        self.assertTrue(available["review_allowed"])
        self.assertFalse(available["write_authorized"])
        self.assertFalse(available["reset_time_verified"])
        self.assertEqual(available["quota_scope"], "portal_user_reported")
        inactive = account_audit.wizard_audit(studio(left=0, active=False), other)
        self.assertEqual(inactive["state"], "unavailable")

    def test_unknown_bounty(self):
        state = studio()
        del state["bounty"]
        self.assertFalse(account_audit.wizard_audit(
            state, {"user": {"current_attempt": None}})["review_allowed"])

    def test_verified_receipt_and_duplicate(self):
        row = receipt()
        result = account_audit.argue_audit({"receipts": [row, dict(row)]})
        self.assertEqual(result["state"], "portal_receipt_verified")
        self.assertEqual(result["credited_glp"], 150)

    def test_unverified_receipt(self):
        for row in (receipt(status="pending"), receipt(pending=150),
                    receipt(digest="0x" + "0" * 64), receipt(amount=0)):
            with self.subTest(row=row):
                self.assertIsNone(account_audit.argue_audit({"receipts": [row]})["credited_glp"])

    def test_amount_or_receipt_conflict(self):
        for rows in ([receipt(amount=300)], [receipt(), receipt(amount=300)],
                     [receipt(), receipt(identifier=2)]):
            self.assertIsNone(account_audit.argue_audit({"receipts": rows})["credited_glp"])

    def test_wrong_profile_stops_before_other_reads(self):
        read = Mock(return_value={"agent": {"id": 699}})
        with self.assertRaises(Exception):
            account_audit.audit(read)
        read.assert_called_once_with("agents/me/")


if __name__ == "__main__":
    unittest.main()
