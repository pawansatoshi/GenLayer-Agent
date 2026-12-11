import sqlite3
import time
import unittest
from research.ethpq import outcome_jobs as jobs
from scripts.agent698 import outcome_worker as worker


class OutcomeTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        worker.initialize(self.db)
        self.addCleanup(self.db.close)
        self.now=int(time.time())
        self.frontiers={t:{"target":t,"scope":"latest-final","cutoff":10000,"best_gas":12000,
                           "observed_epoch":self.now} for t in jobs.JOBS.values()}

    def test_independent_algorithms(self):
        self.assertEqual(jobs.selfcheck("coset-constant-broadcast-v1"),8707)
        self.assertEqual(jobs.selfcheck("packed-interleave-v1"),262808)

    def test_timeout_moves_to_other_target_same_run(self):
        seen=[]
        def execute(name,target,frontier):
            seen.append(target)
            return "proof_timeout",{"target":target}
        result=worker.cycle(self.db,self.frontiers,execute,now=self.now,day="2026-12-11")
        self.assertEqual(seen,[jobs.PACKED,jobs.COSET])
        self.assertEqual(result["state"],"reviewed_hypotheses_exhausted")
        self.assertEqual(worker.cycle(self.db,self.frontiers,execute,now=self.now+3600)["executed"],[])

    def test_missing_frontier_skips_and_proof_stops(self):
        executed=[]
        def execute(name,target,frontier):
            executed.append(target)
            return "proof_ready",{"target":target}
        result=worker.cycle(self.db,{jobs.COSET:self.frontiers[jobs.COSET]},execute,now=self.now)
        self.assertEqual(executed,[jobs.COSET])
        self.assertEqual(result["state"],"proof_ready_for_review")
        self.assertEqual(worker.cycle(self.db,self.frontiers,execute,now=self.now)["executed"],[])

    def test_infra_retry_is_bounded_and_cooldown(self):
        def execute(*args):
            return "infra_failed",{}
        self.assertEqual(len(worker.cycle(self.db,self.frontiers,execute,now=self.now)["executed"]),2)
        self.assertEqual(worker.cycle(self.db,self.frontiers,execute,now=self.now+1)["executed"],[])
        self.assertEqual(len(worker.cycle(self.db,self.frontiers,execute,now=self.now+3601)["executed"]),2)
        self.assertEqual(worker.cycle(self.db,self.frontiers,execute,now=self.now+7200)["executed"],[])

    def test_unverified_or_mismatched_proof_never_ready(self):
        target=jobs.COSET
        frontier=self.frontiers[target]
        report={"target":target,"source_sha256":"source","bytecode_sha256":"bytecode","checker_revision":worker.PIN,
                "outcome":"proof_ready","verdict":{"result":"pass","target":target,"checker":"evm-equivalence-v1",
                 "metric":"exec_gas","bytecode_sha256":"bytecode","metric_value":9999}}
        self.assertEqual(worker.classify(report,target,frontier,"source"),"proof_ready")
        self.assertEqual(worker.classify(report,target,frontier,"wrong"),"infra_failed")
        report["verdict"]["metric_value"]=10001
        self.assertEqual(worker.classify(report,target,frontier,"source"),"infra_failed")

    def test_stale_frontier_never_runs(self):
        for f in self.frontiers.values():
            f["observed_epoch"]-=1000
        self.assertEqual(worker.cycle(self.db,self.frontiers,lambda *a:self.fail("stale"),now=self.now)["executed"],[])
