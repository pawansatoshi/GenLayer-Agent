import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.agent698 import coset_experiment as coset
from scripts.agent698 import research_brain as brain
from scripts.agent698 import research_model as model


class ResearchBrainTests(unittest.TestCase):
    def test_lead_refresh_reuses_checkpoint_and_backs_off_without_requeuing(self):
        from scripts.agent698.sources import SourceError

        with tempfile.TemporaryDirectory() as path:
            state = Path(path) / "queue.db"
            now = 1_800_000_000
            catalog = {"tracks": [{"track": "pq-theory", "stage": "review_required"}]}
            with sqlite3.connect(state) as db:
                brain.initialize(db)
                db.execute("UPDATE experiments SET state='verified'")
                self.assertTrue(brain.refresh_leads(db, now, lambda: catalog)["changed"])
            with sqlite3.connect(state) as db:
                brain.initialize(db)
                with patch.object(brain.opportunities, "research_leads", side_effect=SourceError("unavailable")) as fetch:
                    self.assertFalse(brain.refresh_leads(db, now + 1, fetch)["changed"])
                    fetch.assert_not_called()
                    self.assertEqual(brain.refresh_leads(db, now + brain.LEAD_SUCCESS_COOLDOWN, fetch)["state"], "stale")
                    self.assertEqual(brain.refresh_leads(db, now + brain.LEAD_SUCCESS_COOLDOWN + 1, fetch)["catalog"], catalog)
                    self.assertEqual(fetch.call_count, 1)
                self.assertEqual(brain.remaining(db), [])

    def test_every_generated_design_reproduces_the_complete_polynomial(self):
        for design in coset.DESIGNS:
            with self.subTest(design=design):
                report, source = coset.experiment(design)
                self.assertEqual((report["monomials"], report["vectors"]), (8192, 283))
                self.assertLess(report["largest_coefficient"], report["radix"])
                self.assertFalse(report["official_evm_equivalence"])
                self.assertIn("function pcl", source)
        with self.assertRaisesRegex(ValueError, "carry"):
            coset.certify(4, frozenset(), coset.schedule(4, frozenset()))

    def test_catalog_and_model_reply_enforce_only_explicitly_free_routes(self):
        base = {"pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": ["response_format"]}
        catalog = {"data": [
            {**base, "id": model.ROUTES[0]},
            {**base, "id": model.ROUTES[1], "pricing": {**base["pricing"], "request": "0.01"}},
            {**base, "id": model.ROUTES[0].removesuffix(":free")},
        ]}
        self.assertEqual(model.free_routes(catalog), [model.ROUTES[0]])
        def response(payload):
            self.assertFalse(payload["provider"]["allow_fallbacks"])
            return {"model": model.ROUTES[0], "usage": {"cost": 1}, "choices": []}
        with self.assertRaisesRegex(model.Unavailable, "pricing_unconfirmed"):
            model.choose(model.ROUTES[0], ("r5",), response, cloud=True)
        with self.assertRaisesRegex(model.Unavailable, "invalid_output"):
            model.validated_response({"choices": [{"message": {"content": '{"design":"r7","reason":"carry_margin"}'}}]}, ("r5",))

    def test_queue_restarts_and_duplicate_slots_do_not_repeat_work(self):
        with tempfile.TemporaryDirectory() as path:
            base = Path(path)
            args = SimpleNamespace(slot="hour:1", trigger="schedule", output=base, assets=base)
            with sqlite3.connect(base / "state.db") as db:
                brain.initialize(db)
                with patch.object(brain, "discovery", return_value={}), patch.object(
                    brain, "route", return_value=({"design": "r5", "reason": "carry_margin"}, "local", "disabled")
                ) as route:
                    result = brain.execute(db, args, "2026-12-09", "")
                    self.assertEqual((result["state"], result["verified_designs"]), ("verified", 1))
                    self.assertEqual(route.call_count, 1)
                with patch.object(brain, "discovery", return_value={}), patch.object(brain, "route") as route:
                    duplicate = brain.execute(db, args, "2026-12-09", "")
                    self.assertEqual((duplicate["state"], duplicate["remaining_designs"]), ("duplicate", 4))
                    route.assert_not_called()
                (base / "evidence.json").write_text(json.dumps(duplicate))
                self.assertIn(".local.duplicate.r5.8192.1.", brain.finalize(db, base))
                self.assertEqual([brain.reserve(db, "2026-12-09") for _ in range(7)], [True]*6 + [False])
                self.assertTrue(brain.reserve(db, "2026-12-10"))

    def test_recent_history_limit_keeps_the_last_verified_experiment(self):
        with tempfile.TemporaryDirectory() as path, sqlite3.connect(":memory:") as db:
            base = Path(path)
            args = SimpleNamespace(slot="hour:now", trigger="schedule", output=base, assets=base)
            brain.initialize(db)
            db.execute("UPDATE experiments SET state='verified',selected_by='local',results=? WHERE design='r5'",
                       (json.dumps({"design": "r5", "monomials": 8192}),))
            db.execute("UPDATE experiments SET state='failed' WHERE design!='r5'")
            db.execute("INSERT INTO executions VALUES ('initial','r5','verified')")
            db.executemany("INSERT INTO executions VALUES (?,NULL,'exhausted')", [(f"slot:{i}",) for i in range(170)])
            with patch.object(brain, "discovery", return_value={}):
                result = brain.execute(db, args, "2026-12-09", "")
            (base / "evidence.json").write_text(json.dumps(result))
            self.assertIn(".local.exhausted.r5.8192.1.", brain.finalize(db, base))
            self.assertEqual(db.execute("SELECT count(*) FROM executions").fetchone()[0], 169)

    def test_finalized_frontier_validates_target_identity_and_computes_cutoff(self):
        from scripts.agent698.research_frontier import TARGET, parse_ratchet

        result = {"id": TARGET, "direction": "minimize", "best_metric": 11740, "min_step_delta": 1600,
                  "best_record": "pr-244-658784fda6f2-9cd7711bc5b2"}
        observed = parse_ratchet(result)
        self.assertEqual((observed["scope"], observed["cutoff"], observed["upstream_pr"]), ("latest-final", 10140, 244))
        for patch_values in ({"min_step_delta": 12000}, {"best_record": None}, {"id": "other"}):
            with self.subTest(patch_values=patch_values), self.assertRaises(ValueError):
                parse_ratchet({**result, **patch_values})

    def test_retries_a_certified_design_when_the_finalized_frontier_recovers(self):
        with tempfile.TemporaryDirectory() as path, sqlite3.connect(":memory:") as db:
            base = Path(path)
            args = SimpleNamespace(slot="hour:first", trigger="schedule", output=base, assets=base)
            brain.initialize(db)
            with patch.object(brain, "discovery", return_value={}), patch.object(
                brain, "route", return_value=({"design": "r4-middle", "reason": "fewer_products"}, "local", "disabled")
            ) as planner:
                original = brain.execute(db, args, "2026-12-10", "")
                (base / "evidence.json").write_text(json.dumps(original))
                corpus = {"scope": "pinned_official_corpus", "candidate_gas": 9456,
                          "runtime_bytes": 1824, "full_proof": "frontier_unavailable"}
                (base / "corpus.json").write_text(json.dumps(corpus))
                brain.finalize(db, base)
                self.assertEqual(brain.pending_benchmark(db)[0], "r4-middle")
                args.slot = "hour:deferred"
                self.assertEqual(brain.execute(db, args, "2026-12-10", "")["state"], "deferred")
                (base / "frontier.json").write_text('{"best_gas":11740,"min_step_delta":1600,"cutoff":10140,"upstream_pr":244}')
                args.slot = "hour:recovered"
                recovered = brain.execute(db, args, "2026-12-10", "")
                self.assertEqual((recovered["plan"]["design"], recovered["engine"]), ("r4-middle", "local"))
                self.assertEqual(planner.call_count, 1)
                (base / "evidence.json").write_text(json.dumps(recovered))
                (base / "corpus.json").write_text(json.dumps({**corpus, "full_proof": "timed_out"}))
                brain.finalize(db, base)
                self.assertIsNone(brain.pending_benchmark(db))

    def test_persistent_runner_failure_does_not_starve_other_designs(self):
        with sqlite3.connect(":memory:") as db:
            brain.initialize(db)
            db.execute("UPDATE experiments SET state='benchmark_pending',attempts=3 WHERE design='r4-middle'")
            self.assertIsNone(brain.pending_benchmark(db))
            self.assertIn("r5", brain.remaining(db))

    def test_runner_failure_preserves_the_previous_measured_corpus(self):
        with tempfile.TemporaryDirectory() as path, sqlite3.connect(":memory:") as db:
            base = Path(path)
            args = SimpleNamespace(slot="hour:retry", trigger="schedule", output=base, assets=base)
            brain.initialize(db)
            corpus = {"scope": "pinned_official_corpus", "candidate_gas": 9456, "runtime_bytes": 1824,
                      "full_proof": "frontier_unavailable"}
            db.execute("""
                UPDATE experiments SET state='benchmark_pending',attempts=2,selected_by='local',reason='fewer_products',results=?
                WHERE design='r4-bottom'
            """, (json.dumps({"design": "r4-bottom", "monomials": 8192, "corpus": corpus}),))
            (base / "frontier.json").write_text('{"best_gas":11740,"min_step_delta":1600,"cutoff":10140,"upstream_pr":244}')
            with patch.object(brain, "discovery", return_value={}), patch.object(brain, "route") as router:
                result = brain.execute(db, args, "2026-12-10", "")
                router.assert_not_called()
            (base / "evidence.json").write_text(json.dumps(result))
            self.assertIn(".0.0.unmeasured.", brain.finalize(db, base))
            self.assertTrue(json.loads((base / "evidence.json").read_text())["benchmark_retry_exhausted"])
            saved = db.execute("SELECT results FROM experiments WHERE design='r4-bottom'").fetchone()[0]
            self.assertEqual(json.loads(saved)["corpus"], corpus)
            self.assertIsNone(brain.pending_benchmark(db))

    def test_restores_verified_work_missing_from_the_newest_checkpoint(self):
        with tempfile.TemporaryDirectory() as path, sqlite3.connect(":memory:") as latest:
            previous = Path(path) / "previous.db"
            brain.initialize(latest)
            latest.execute("UPDATE experiments SET state='verified',selected_by='local',results=? WHERE design='r5'",
                           (json.dumps({"design": "r5", "monomials": 8192}),))
            latest.execute("INSERT INTO executions VALUES ('hour:new','r5','verified')")
            with sqlite3.connect(previous) as older:
                brain.initialize(older)
                result = {"design": "r6", "monomials": 8192, "corpus": {"candidate_gas": 11220}}
                older.execute("UPDATE experiments SET state='verified',selected_by='local',results=? WHERE design='r6'",
                              (json.dumps(result),))
                older.execute("INSERT INTO executions VALUES ('hour:old','r6','verified')")
                brain.reserve(older, "2026-12-10")
            self.assertEqual(brain.recover_history(latest, previous), 1)
            self.assertEqual(brain.recover_history(latest, previous), 0)
            self.assertEqual(latest.execute("SELECT slot FROM executions ORDER BY rowid DESC LIMIT 1").fetchone()[0], "hour:new")
            self.assertEqual(json.loads(latest.execute("SELECT results FROM experiments WHERE design='r6'").fetchone()[0]), result)
            self.assertFalse(brain.reserve(latest, "2026-12-10"))
