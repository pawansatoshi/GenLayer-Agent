import hashlib
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time
import unittest
from unittest.mock import patch
from research.ethpq import outcome_jobs as jobs
from scripts.agent698 import outcome_worker as worker


class OutcomeTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        worker.initialize(self.db)
        self.addCleanup(self.db.close)
        # Preserve the earlier bounded-policy unit fixtures; production policy has a separate test.
        for key,value in (("MAX_PER_RUN",2),("MAX_DAILY",4),("MAX_TARGET_DAILY",2)):
            guard=patch.object(worker,key,value)
            guard.start()
            self.addCleanup(guard.stop)
        self.now=int(time.time())
        self.frontiers={t:{"target":t,"scope":"latest-final","cutoff":10000,"best_gas":12000,
                           "observed_epoch":self.now} for t in (jobs.COSET,jobs.PACKED)}

    def proof(self, target):
        digest=hashlib.sha256(b"\x01").hexdigest()
        return {"target":target,"source_sha256":hashlib.sha256(b"source").hexdigest(),
                "bytecode_sha256":digest,"checker_revision":worker.PIN,"outcome":"proof_ready",
                "artifact":{"target":target,"source":"source","bytecode":"0x01"},
                "verdict":{"result":"pass","checker":"evm-equivalence-v1","metric":"exec_gas",
                           "target":target,"bytecode_sha256":digest,"metric_value":9999}}

    def test_daily_claim_is_atomic_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"research.sqlite3"
            with sqlite3.connect(path) as db:
                worker.initialize(db)
            def claim(now):
                with sqlite3.connect(path) as db:
                    return worker.claim_daily_cycle(db,"2026-12-12",now)
            with ThreadPoolExecutor(max_workers=2) as threads:
                self.assertEqual(sum(threads.map(claim,[self.now,self.now+1])),1)
            self.assertFalse(claim(self.now+2))
            with sqlite3.connect(path) as db:
                self.assertTrue(worker.claim_daily_cycle(db,"2026-12-13",self.now+86400))

    def test_no_daily_claim_without_a_fresh_frontier_and_no_second_cycle(self):
        def execute(name,target,frontier):
            return "proof_timeout",{"target":target}
        self.assertFalse(worker.cycle(self.db,{},execute,daily=True,day="2026-12-12")["executed"])
        self.assertTrue(worker.cycle(self.db,self.frontiers,execute,daily=True,day="2026-12-12")["executed"])
        self.assertEqual(worker.cycle(self.db,self.frontiers,execute,daily=True,day="2026-12-12")["state"],
                         "daily_complete_or_in_progress")

    def test_new_cutoff_or_code_cap_cannot_export_preserved_proof(self):
        target=jobs.COSET
        report=self.proof(target)
        frontier=self.frontiers[target]
        self.assertEqual(worker.ready_qualification(report,target,frontier),"review_ready")
        self.assertEqual(worker.ready_qualification(report,target,{**frontier,"cutoff":9998}),"frontier_superseded")
        report["target_byte_limit"]=0
        self.assertEqual(worker.ready_qualification(report,target,frontier),"invalid_evidence")
        self.assertEqual(worker.ready_qualification(report,target,None),"frontier_unavailable")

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
        self.assertEqual(result["state"],"checkpointed")
        follow=worker.cycle(self.db,self.frontiers,execute,now=self.now+3600,day="2026-12-11")
        self.assertEqual(len(follow["executed"]),2)
        self.assertEqual(worker.cycle(self.db,self.frontiers,execute,now=self.now+7200,day="2026-12-11")["executed"],[])

    def test_missing_frontier_skips_and_proof_stops(self):
        executed=[]
        def execute(name,target,frontier):
            executed.append(target)
            return "proof_ready",self.proof(target)
        result=worker.cycle(self.db,{jobs.COSET:self.frontiers[jobs.COSET]},execute,now=self.now)
        self.assertEqual(executed,[jobs.COSET])
        self.assertEqual(result["state"],"proof_ready_for_review")
        self.assertEqual(len(worker.cycle(self.db,self.frontiers,execute,now=self.now)["executed"]),1)
        self.assertEqual(executed,[jobs.COSET,jobs.PACKED])

    def test_infra_retry_is_bounded_and_cooldown(self):
        def execute(*args):
            return "infra_failed",{}
        self.assertEqual(len(worker.cycle(self.db,self.frontiers,execute,now=self.now)["executed"]),2)
        self.assertEqual(len(worker.cycle(self.db,self.frontiers,execute,now=self.now+1)["executed"]),2)
        self.assertEqual(worker.cycle(self.db,self.frontiers,execute,now=self.now+3601)["executed"],[])
        self.assertEqual(worker.cycle(self.db,self.frontiers,execute,now=self.now+7200)["executed"],[])

    def test_unverified_or_mismatched_proof_never_ready(self):
        target=jobs.COSET
        frontier=self.frontiers[target]
        source_sha=hashlib.sha256(b"source").hexdigest()
        digest=hashlib.sha256(b"\x01").hexdigest()
        report={"target":target,"source_sha256":source_sha,"bytecode_sha256":digest,"checker_revision":worker.PIN,
                "artifact":{"target":target,"source":"source","bytecode":"0x01"},
                "outcome":"proof_ready","verdict":{"result":"pass","target":target,"checker":"evm-equivalence-v1",
                 "metric":"exec_gas","bytecode_sha256":digest,"metric_value":9999}}
        self.assertEqual(worker.classify(report,target,frontier,source_sha),"proof_ready")
        self.assertEqual(worker.classify(report,target,frontier,"wrong"),"infra_failed")
        report["verdict"]["metric_value"]=10001
        self.assertEqual(worker.classify(report,target,frontier,"source"),"infra_failed")

    def test_stale_frontier_never_runs(self):
        for f in self.frontiers.values():
            f["observed_epoch"]-=1000
        self.assertEqual(worker.cycle(self.db,self.frontiers,lambda *a:self.fail("stale"),now=self.now)["executed"],[])

    def test_synthesized_grammar_is_bounded_distinct_and_correct(self):
        self.assertEqual(len(jobs.VARIANTS),13)
        sources=set()
        for name in jobs.VARIANTS:
            with self.subTest(name=name):
                source,optimize=jobs.candidate_source(name)
                self.assertTrue(optimize)
                self.assertGreater(jobs.candidate_selfcheck(name),8000)
                self.assertNotIn(source,sources)
                sources.add(source)

    def test_failed_target_does_not_block_other_targets_or_repeat_terminal_job(self):
        seen=[]
        def execute(name,target,frontier):
            seen.append(name)
            return "screened_out",{"candidate_gas":15000,"frontier_cutoff":10000}
        worker.cycle(self.db,self.frontiers,execute,now=self.now,day="2026-12-11")
        worker.cycle(self.db,self.frontiers,execute,now=self.now+1,day="2026-12-11")
        self.assertEqual(len(seen),4)
        self.assertEqual(len(set(seen)),4)
        self.assertEqual(len(worker.cycle(self.db,self.frontiers,execute,now=self.now+86400,day="2026-12-12")["executed"]),2)

    def test_closed_catalog_jobs_are_retired_without_destroying_history(self):
        self.db.execute("UPDATE outcome_jobs SET state='screened_out' WHERE job='packed-interleave-v1'")
        worker.apply_catalog(self.db,{jobs.PACKED},{jobs.COSET,jobs.FALCON})
        self.assertEqual(self.db.execute("SELECT count(*) FROM outcome_jobs WHERE target=? AND state='retired'",(jobs.PACKED,)).fetchone()[0],4)
        self.assertEqual(self.db.execute("SELECT state FROM outcome_jobs WHERE job='packed-interleave-v1'").fetchone()[0],"screened_out")
        worker.apply_catalog(self.db,set(),{jobs.PACKED})
        self.assertEqual(self.db.execute("SELECT count(*) FROM outcome_jobs WHERE target=? AND state='queued'",(jobs.PACKED,)).fetchone()[0],4)

    def test_falcon_implementations_and_cross_target_recovery(self):
        for name in jobs.FALCON_JOBS:
            self.assertGreater(jobs.candidate_selfcheck(name),66000)
            self.assertIn("0x254db0af",jobs.candidate_source(name)[0])
        worker.apply_catalog(self.db,{jobs.PACKED},{jobs.COSET,jobs.FALCON})
        frontiers={jobs.COSET:self.frontiers[jobs.COSET],jobs.FALCON:{**self.frontiers[jobs.COSET],"target":jobs.FALCON}}
        seen=[]
        def execute(name,target,frontier):
            seen.append(target)
            return "screened_out",{"candidate_gas":12000,"frontier_cutoff":10000}
        with patch.object(worker,"MAX_PER_RUN",4),patch.object(worker,"MAX_DAILY",8),patch.object(worker,"MAX_TARGET_DAILY",4):
            result=worker.cycle(self.db,frontiers,execute,now=self.now)
            self.assertEqual(len(result["executed"]),4)
            self.assertEqual(seen.count(jobs.FALCON),2)
            self.assertEqual(seen.count(jobs.COSET),2)
