import unittest
from scripts import wizard as w
from scripts.agent698.wizard_review import review_plan


class WizardReviewTests(unittest.TestCase):
    def setUp(self):
        self.history = w.read_history()
        self.report = {"state":"eligible_for_review","attempts_left":5,
                       "contract":w.CONTRACT,"history":{"given_attempts":0}}
        self.checkpoint = self.history["attempts"][-1]["id"]

    def entry(self, family="fixture", argument="Ordinary gameplay fixture"):
        return {"family":family,"argument":argument,"reviewed":True,
                "after_attempt":self.checkpoint,"contract":w.CONTRACT}

    def plan(self, entries, report=None):
        return review_plan(self.report if report is None else report, self.history,
                           {"agent":698,"entries":entries})

    def test_empty_bank_and_no_verified_win(self):
        result = self.plan([])
        self.assertEqual(result["next"],"new_reviewed_candidates_needed")
        self.assertFalse(result["winning_strategy_verified"])
        self.assertFalse(result["automatic_signing"])

    def test_scope_deduplication_and_limit(self):
        entries = [self.entry(), self.entry("different", "  ORDINARY gameplay fixture  "),
                   self.entry("fixture", "another fixture"),
                   self.entry("stale") | {"after_attempt":1},
                   self.entry("unknown contract") | {"contract":w.LEGACY_CONTRACT},
                   self.entry("unreviewed") | {"reviewed":False}]
        entries += [self.entry("fixture-"+str(i),"Review fixture "+str(i)) for i in range(8)]
        result = self.plan(entries, self.report | {"attempts_left":2})
        self.assertEqual(result["candidate_count"],2)
        self.assertEqual(result["daily_cap"],2)

    def test_failed_strategy_excluded(self):
        prior = self.history["attempts"][-1]
        self.assertEqual(self.plan([self.entry(prior["strategy"],prior["argument"])])["candidate_count"],0)

    def test_stop_conditions(self):
        for state in ("wait_for_eligibility","bounty_closed","bounty_won_verify_credit",
                      "deployment_review_required","reconcile_existing_attempt"):
            result = self.plan([self.entry()], self.report | {"state":state})
            self.assertEqual(result["daily_cap"],0)
            self.assertEqual(result["candidate_count"],0)

    def test_wrong_agent_fails(self):
        with self.assertRaises(w.WizardError):
            review_plan(self.report, self.history, {"agent":2028,"entries":[]})


if __name__ == "__main__":
    unittest.main()
