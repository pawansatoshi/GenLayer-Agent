"""Run the real scheduled CLI against a localhost Portal. No account, funds, or external requests."""
import contextlib
import copy
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from scripts.agent698 import missions, monitor, routine, sources
from scripts.agent698.ledger import Ledger

TASK = routine.TASK
TX = "0x" + "12"*32
ENTRY = {"key": TASK, "proof": "taskmarket_purchase", "done": False, "reward_glp": 300,
         "steps": ["POST " + sources.PORTAL + routine.DETAIL + "runs/ with an empty body."]}
DETAIL = {**ENTRY, "run": None, "verified_runs": 0, "quota_scope": "account", "remaining": 1}
PROFILE = {"agent": {"id": 698, "address": sources.WALLET, "linked": True},
           "tasks": [ENTRY], "locked_tasks": [], "receipts": []}
CREDIT = {"status": "verified", "id": 8001, "tx_hash": TX, "credited_glp": 300, "pending_glp": 0}
OBSERVED = missions.Observation("settlement_verified", "review_existing_portal_proof", TX)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, value, status=200):
        self.send_response(status)
        if status == 429:
            self.send_header("Retry-After", "7200")
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())

    def do_GET(self):
        s = self.server
        s.calls.append(("GET", self.path))
        if s.error:
            return self.respond({"raw": "SENSITIVE_FIXTURE"}, s.error)
        if self.path == "/agents/me/":
            if s.race and s.reserved:
                s.profile["tasks"][0].update(done=True)
            return self.respond(s.profile)
        if self.path == "/"+routine.DETAIL:
            return self.respond(s.detail)
        self.respond({}, 404)

    def do_POST(self):
        s = self.server
        body = self.rfile.read(int(self.headers["Content-Length"]))
        s.calls.append(("POST", self.path, body))
        if s.drop:
            self.close_connection = True
            return
        if s.reject:
            return self.respond({"raw": "SENSITIVE_FIXTURE"}, s.reject)
        s.detail.update(done=True, run=dict(CREDIT), verified_runs=1)
        self.respond({"new_runs": 1})


class RoutineTests(unittest.TestCase):
    def setUp(self):
        self.server = s = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        s.profile, s.detail = copy.deepcopy(PROFILE), copy.deepcopy(DETAIL)
        s.calls, s.error, s.drop, s.reject, s.race, s.reserved = [], 0, False, 0, False, False
        thread = threading.Thread(target=s.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/"ledger.sqlite3"
        self.lock = Mock()
        self.stage = "idle"
        self.lock.request.side_effect = self.coordinate
        self.log = io.StringIO()
        self.enterContext(patch.object(sources, "PORTAL", f"http://127.0.0.1:{s.server_port}/"))
        self.enterContext(patch.dict(monitor.PARTNERS, {TASK: lambda: OBSERVED}))
        self.enterContext(patch.object(monitor, "Coordinator", return_value=self.lock))
        # Simulate a first-ever settlement. The production history is separately tested below.
        self.archived = routine.HISTORY
        self.enterContext(patch.object(routine, "HISTORY", ()))

    def coordinate(self, verb):
        if verb == "reserve":
            self.server.reserved = True
            self.stage = "reserved"
        elif verb == "intent":
            self.assertEqual(Ledger(self.path).unresolved()[0][2], "claimed")
            self.stage = "intent"
        return {"stage": self.stage}

    def tick(self, **env):
        now = datetime.now(timezone.utc).replace(minute=18, second=0, microsecond=0)
        defaults = dict(GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="schedule", GITHUB_RUN_ATTEMPT="1",
                        GITHUB_REF="refs/heads/main", GITHUB_RUN_ID="101", AGENT698_ROUTINE_MODE="existing-proof",
                        GITHUB_REPOSITORY="pawansatoshi/GenLayer-Agent", GENLAYER_PORTAL_API_KEY="LOCAL_FIXTURE")
        args = ["monitor", "observe", "--journal", str(self.path), "--execute-reviewed-free",
                "--cron", "17 * * * *", "--scheduled-at", now.isoformat()]
        with patch.dict(os.environ, defaults | env, clear=True), patch("sys.argv", args), \
                contextlib.redirect_stdout(self.log):
            monitor.main()
        return json.loads(self.log.getvalue().splitlines()[-1])

    def posts(self):
        return [c for c in self.server.calls if c[0] == "POST"]

    def test_end_to_end_one_post_and_duplicate_slot(self):
        r = self.tick()
        self.assertEqual(r[TASK]["execution"], "portal_acknowledged")
        self.assertTrue(r["_routine"]["portal_post_attempted"])
        self.assertEqual(self.posts(), [("POST", "/"+routine.DETAIL+"runs/", b"{}")])
        self.assertEqual([c.args[0] for c in self.lock.request.call_args_list], ["reconcile", "reserve", "intent"])
        self.lock.complete.assert_called_once()
        self.assertEqual(self.tick(GITHUB_RUN_ID="102")["_coverage"], "already_covered")
        self.assertEqual(len(self.posts()), 1)
        self.assertFalse(Ledger(self.path).unresolved())
        self.assertTrue(Ledger(self.path).has_receipt(TASK))
        self.assertNotIn("LOCAL_FIXTURE", self.log.getvalue())
        self.assertNotIn(TX, self.log.getvalue())
        print("ROUTINE_EVIDENCE", json.dumps({"provider":"loopback", "live":False,
              "action":"existing_settlement_check", "post_count":len(self.posts()),
              "duplicate_slot_posts":len(self.posts())-1, "journal":"confirmed",
              "wizard_submissions":0, "result":r[TASK]["execution"]}, sort_keys=True))

    def test_ambiguous_restart_requires_matching_receipt(self):
        self.server.drop = True
        with self.assertRaisesRegex(SystemExit, "incomplete"):
            self.tick()
        ledger = Ledger(self.path)
        self.assertEqual(ledger.unresolved()[0][2], "uncertain")
        self.assertEqual(len(self.posts()), 1)
        self.assertIsNotNone(ledger.breaker("portal", 0))
        with self.assertRaisesRegex(SystemExit, "circuit open"):
            self.tick(GITHUB_RUN_ID="102")
        # Advance the local breaker clock without resetting an account quota.
        with ledger.connection() as db:
            db.execute("UPDATE provider_breaker SET retry_at=0")
        self.stage = "idle"
        self.server.detail.update(done=True, run=CREDIT | {"tx_hash": "0x"+"13"*32})
        with self.assertRaisesRegex(SystemExit, "incomplete"):
            self.tick(GITHUB_RUN_ID="103")
        self.assertTrue(ledger.unresolved())
        self.server.detail["run"] = CREDIT
        r = self.tick(GITHUB_RUN_ID="104")
        self.assertEqual(r[TASK]["execution"], "reconciled")
        print("ROUTINE_RECOVERY", json.dumps({"provider":"loopback","live":False,
              "post_count":len(self.posts()),"result":r[TASK]["execution"],"stale_receipt":"declined"}))
        self.assertFalse(ledger.unresolved())
        self.assertEqual(len(self.posts()), 1)

    def test_archive_survives_missing_receipts(self):
        with patch.object(routine, "HISTORY", self.archived):
            row = self.tick()[TASK]
        self.assertTrue(row["verified_history"])
        self.assertTrue(Ledger(self.path).has_receipt("argue-fun"))
        self.assertFalse(self.posts())

    def test_emergency_stop_and_concurrent_account_change(self):
        self.lock.request.side_effect = [{"stage":"idle"}, monitor.CoordinationError("operations_disabled")]
        with self.assertRaisesRegex(SystemExit, "incomplete"):
            self.tick()
        self.lock.request.side_effect = self.coordinate
        self.server.race = True
        with self.assertRaisesRegex(SystemExit, "incomplete"):
            self.tick(GITHUB_RUN_ID="102")
        self.assertFalse(self.posts())
        self.assertFalse(Ledger(self.path).unresolved())

    def test_auth_throttling_and_outage(self):
        for code in (401, 403, 429, 503):
            with self.subTest(code=code):
                self.path = self.path.with_name(str(code))
                self.server.error = code
                with self.assertRaises(SystemExit):
                    self.tick()
                count = len(self.server.calls)
                with self.assertRaisesRegex(SystemExit, "circuit open"):
                    self.tick()
                self.assertEqual(len(self.server.calls), count)
                if code == 429:
                    _, until = Ledger(self.path).breaker("portal", 0)
                    self.assertGreater(until, datetime.now(timezone.utc).timestamp()+7100)
        self.assertFalse(self.posts())
        self.assertNotIn("SENSITIVE_FIXTURE", self.log.getvalue())
        self.lock.request.assert_not_called()

    def test_write_rate_limit_not_retried(self):
        self.server.reject = 429
        with self.assertRaisesRegex(SystemExit, "incomplete"):
            self.tick()
        self.assertEqual(len(self.posts()), 1)
        self.assertTrue(Ledger(self.path).unresolved())
        self.lock.complete.assert_not_called()

    def test_unknown_locked_closed_exhausted_duplicate(self):
        for change in ({"quota_scope":None}, {"quota_scope":"agent"}, {"remaining":None},
                       {"remaining":True}, {"remaining":0}, {"is_active":False}, {"closed":True},
                       {"locked":True}, {"status":"unexpected"}, {"done":True}, {"run":CREDIT},
                       {"verified_runs":1}, {"pending_glp":5}, {"proof":"reported"}):
            with self.subTest(change=change):
                self.assertFalse(routine.available(PROFILE, DETAIL | change))
        for profile in (PROFILE | {"tasks":[], "locked_tasks":[ENTRY]},
                        PROFILE | {"tasks":[ENTRY | {"steps":["POST https://example.invalid"]}]},
                        PROFILE | {"receipts":[{"task_key":TASK,"id":4,"status":"pending"}]}):
            self.assertFalse(routine.available(profile, DETAIL))
        self.assertFalse(self.posts())

    def test_unresolved_identity_and_manual_gates(self):
        for change in ({"linked":False},{"wallet_linked":False},{"wallet_address":"0x"+"44"*20},
                       {"id":699},{"address":"0x"+"33"*20},{"linked":None}):
            with self.assertRaises(sources.SourceError):
                routine.checked_catalog(PROFILE | {"agent":PROFILE["agent"] | change})
        ledger = Ledger(self.path)
        ledger.claim("other", "active")
        with self.assertRaisesRegex(SystemExit, "incomplete"):
            self.tick()
        self.assertFalse(self.posts())

    def test_dry_run_no_main_authorization(self):
        for n, env in enumerate(({"AGENT698_ROUTINE_MODE":""}, {"GITHUB_RUN_ATTEMPT":"2"},
                                 {"GITHUB_REF":"refs/heads/other"}, {"GITHUB_EVENT_NAME":"workflow_dispatch"})):
            self.path = self.path.with_name(str(n))
            self.assertEqual(self.tick(**env)["_routine"]["mode"], "observe")
        self.assertFalse(self.posts())

    def test_stale_or_unverified_credit(self):
        for bad in ({"status":"pending"}, {"pending_glp":1}, {"id":None}, {"receipt_id":""}, {"tx_hash":None},
                    {"credited_glp":0}, {"credited_glp":True}, {"transaction_hash":"different"}):
            self.assertIsNone(routine.matching_credit(DETAIL | {"done":True, "run":CREDIT | bad}, TX))
        self.assertIsNone(routine.matching_credit({"done":True}, TX))

    def test_server_backoff_and_single_write_budget(self):
        now = [1000]
        b = routine.PortalBudget(Ledger(self.path), lambda: now[0])
        with self.assertRaises(sources.SourceError):
            b.call(lambda: {"retry_after":4500})
        now[0] += 4500
        with self.assertRaises(sources.SourceError):
            b.call(lambda: {})
        now[0] += 2
        b.call(lambda: {}, write=True)
        with self.assertRaises(sources.SourceError):
            b.call(lambda: {}, write=True)

    def test_only_final_authoritative_account_read_permits_intent(self):
        original = self.coordinate

        def compete(verb):
            if verb == "reserve":
                self.server.detail["remaining"] = 0
            return original(verb)
        self.lock.request.side_effect = compete
        with self.assertRaisesRegex(SystemExit, "incomplete"):
            self.tick()
        self.assertFalse(self.posts())
        self.assertNotIn("intent", [c.args[0] for c in self.lock.request.call_args_list])

    def test_authority_and_bounty_classification(self):
        wizard = {"chain":{"chain_id":61999, "rpc_url":"https://studio.genlayer.com/api",
                           "contract_address":missions.REVIEWED_WIZARD_CONTRACT},
                  "is_active":True, "bounty":{"winners_count":20,"max_winners":21},
                  "user":{"current_attempt":None,"quota_scope":"account","attempts_left_today":0,"bounty_won":False}}
        studio = {"wizard":wizard,"odyssey":{"user":{"current_attempt":None}}}

        def classify():
            return routine.classify("wizard", {"locked":False,"done":True},
                                    {"reward":"credited","state":"eligible_for_review"}, studio, False)
        self.assertEqual(classify(),"blocked")
        wizard["user"].update(attempts_left_today=5)
        self.assertEqual(classify(),"owner_controlled")
        wizard["user"].update(quota_scope="agent")
        self.assertEqual(classify(),"blocked")
        wizard["user"].update(quota_scope="account")
        wizard["bounty"]["winners_count"] = 21
        self.assertEqual(classify(),"blocked")
        wizard["bounty"]["winners_count"] = 20
        wizard["is_active"] = False
        self.assertEqual(classify(),"blocked")
        self.assertFalse(self.posts())

    def test_participation_credit_cannot_prove_bounty(self):
        wizard = {"chain": {"chain_id": 61999, "rpc_url": "https://studio.genlayer.com/api",
                            "contract_address": missions.REVIEWED_WIZARD_CONTRACT},
                  "is_active": True, "bounty": {"winners_count": 21, "max_winners": 21},
                  "user": {"current_attempt": None, "attempts_left_today": 3, "bounty_won": True}}
        profile = PROFILE | {"tasks": [{"key": "wizard", "done": True}],
                             "receipts": [{"id": "wizard:participation", "task_key": "wizard",
                                           "status": "verified", "credited_glp": 50, "pending_glp": 0}]}
        pages = {"agents/me/": profile, "wizard/": wizard, "trials/": {"user": {"current_attempt": None}}}
        row = monitor.collect(pages.__getitem__, Ledger(self.path))["wizard"]
        self.assertEqual(row["classification"], "awaiting_verification")
        self.assertEqual(row["next"], "reconcile_existing_attempt")
        self.assertEqual(row["bounty_credit"], "requires_attempt_receipt")
        self.assertFalse(self.posts())

    def test_catalog_and_receipt_conflicts(self):
        for rows in ([ENTRY, ENTRY], [None], [{}], [ENTRY | {"done":"false"}]):
            with self.assertRaises(sources.SourceError):
                routine.checked_catalog(PROFILE | {"tasks":rows})
        with self.assertRaises(sources.SourceError):
            missions.reward_state(TASK, OBSERVED, [(507,"verified",300,0,TX),("507","pending",0,300,TX)])
        self.assertEqual(missions.reward_state(TASK,OBSERVED,[(507,"rejected",300,0,TX)]),"unverified")
        self.assertFalse(self.posts())

    def test_receipt_evidence_is_idempotent(self):
        from scripts.agent698.ledger import Conflict
        journal = Ledger(self.path)
        self.assertTrue(journal.remember_receipt(TASK, "507", 300))
        self.assertFalse(Ledger(self.path).remember_receipt(TASK, 507, 300))
        with self.assertRaises(Conflict):
            journal.remember_receipt(TASK, 507, 150)
        self.assertTrue(self.tick()[TASK]["prior_proof"])
        self.assertFalse(self.posts())

    def test_evidence_sync_uses_only_verified_ids_and_deduplicates_after_restart(self):
        self.server.profile["receipts"] = [
            {"task_key":TASK, "id":507, "status":"verified", "credited_glp":300, "pending_glp":0},
            {"task_key":TASK, "id":999, "status":"pending", "credited_glp":300, "pending_glp":300}]
        row = self.tick(GITHUB_EVENT_NAME="workflow_dispatch")[TASK]
        self.assertEqual(row["verified_receipts_added"],1)
        row = self.tick()[TASK]
        self.assertEqual(row["verified_receipts_added"],0)
        self.assertFalse(self.posts())
        with Ledger(self.path).connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM routine_receipts").fetchone(),(1,))
