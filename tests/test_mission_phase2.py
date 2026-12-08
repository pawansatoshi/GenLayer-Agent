import base64
import hashlib
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

from scripts.agent698 import missions, monitor, research, sources
from scripts.agent698.ledger import Conflict, Ledger

DIGEST = "0x" + "6a" * 32
BLOCK = "0x" + "9b" * 32
WORKER = "0x" + "98" * 20


class LedgerTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "journal.sqlite3"
        self.ledger = Ledger(self.path)

    def test_durable_dedupe_and_restart_recovery(self):
        value = {"not_stored_as_plaintext": "test-private-portal-value"}
        self.assertTrue(self.ledger.observe("wizard", "in_flight", value))
        reopened = Ledger(self.path)
        self.assertFalse(reopened.observe("wizard", "in_flight", value))
        self.assertNotIn(b"test-private-portal-value", self.path.read_bytes())
        operation = self.ledger.claim("wizard", "stable_attempt_identity")
        reopened = Ledger(self.path)
        self.assertEqual(reopened.unresolved(), [(operation, "wizard", "claimed")])
        with self.assertRaises(Conflict):
            reopened.claim("odyssey", "different_mission")
        reopened.transition(operation, "uncertain")
        with self.assertRaises(ValueError):
            reopened.transition(operation, "failed")
        reopened.transition(operation, "confirmed", evidence={"receipt": DIGEST})
        self.assertFalse(reopened.unresolved())
        with self.assertRaises(Conflict):
            reopened.claim("wizard", "stable_attempt_identity")
        self.assertTrue(reopened.claim("odyssey", "different_mission"))

    def test_only_one_concurrent_claim(self):
        def reserve(index):
            try:
                self.ledger.claim("wizard" if index % 2 else "odyssey", index)
            except Conflict:
                return False
            return True
        with ThreadPoolExecutor(max_workers=8) as workers:
            self.assertEqual(sum(workers.map(reserve, range(20))), 1)

    def test_public_proof_is_journaled_and_cannot_be_reattributed(self):
        profile = {"agent":{"id":698,"address":sources.WALLET},"tasks":[{"key":"argue-fun"}]}
        partners = {"argue-fun":lambda:missions.Observation("existing_proof_verified", "reconcile_existing_portal_receipt", [DIGEST])}
        first = monitor.collect(Mock(return_value=profile), self.ledger, partners)
        self.assertTrue(first["argue-fun"]["new_evidence"])
        reopened = Ledger(self.path)
        self.assertFalse(monitor.collect(Mock(return_value=profile), reopened, partners)["argue-fun"]["new_evidence"])
        with self.assertRaises(Conflict):
            reopened.record_verified_transaction("different-mission", 8453, DIGEST)
        reopened.record_verified_transaction("different-mission", 4217, DIGEST)

    def test_discovery_restart_handles_unknown_and_reconciles_existing_credit(self):
        profile = {"agent": {"id": 698, "address": sources.WALLET},
                   "tasks": [{"key": "unreviewed-task", "steps": ["arbitrary remote text"]}, {"key": "pnp-ethpq"}],
                   "locked_tasks": [{"key": "locked-test"}], "receipts": []}
        read = Mock(return_value=profile)
        partners = {"pnp-ethpq": lambda: missions.Observation("contribution_merged", "review_existing_portal_receipt", 260)}
        outcome = monitor.collect(read, self.ledger, partners)
        self.assertEqual(outcome["unreviewed-task"]["next"], "review_official_requirements")
        self.assertEqual(outcome["locked-test"]["state"], "locked")
        read.assert_called_once_with("agents/me/")
        reopened = Ledger(self.path)
        self.assertEqual(monitor.collect(read, reopened, partners)["pnp-ethpq"]["next"], "await_new_evidence_or_review")
        profile["receipts"] = [{"task_key":"pnp-ethpq", "receipt_id":1, "credited_glp":20}]
        self.assertEqual(monitor.collect(read, reopened, partners)["pnp-ethpq"]["next"], "monitor_only")
        profile["agent"]["id"] = 999
        with self.assertRaises(sources.SourceError):
            monitor.collect(read, reopened, partners)

    def test_odyssey_progress_creates_new_evidence_at_same_attempt_count(self):
        profile = {"agent":{"id":698,"address":sources.WALLET},"tasks":[{"key":"odyssey"}]}
        odyssey = {"is_active":True, "chain":{"chain_id":61999,"rpc_url":"https://studio.genlayer.com/api"},
                   "user":{"current_attempt":None,"attempts_left_today":2,"completed":["ask"]}}
        payloads = {"agents/me/":profile, "trials/":odyssey, "wizard/":{"user":{"current_attempt":None}}}
        self.assertEqual(monitor.collect(payloads.__getitem__, self.ledger)["odyssey"]["next"], "review_odyssey_bench")
        odyssey["user"]["completed"].append("bench")
        reopened = Ledger(self.path)
        self.assertEqual(monitor.collect(payloads.__getitem__, reopened)["odyssey"]["next"], "review_odyssey_court")
        self.assertEqual(monitor.collect(payloads.__getitem__, reopened)["odyssey"]["next"], "await_new_evidence_or_review")


class EvidenceTests(unittest.TestCase):
    def create_payout(self):
        task = {"id": missions.TASK_ID, "chainId":4217, "requester":sources.WALLET, "reward":"1000000",
                "evaluator":"0x967571c1332800d72eee2e381984155748599246", "verifiedBy":["tap:identity:verified"],
                "claimedBy":WORKER, "awardCount":1,
                "awards":[{"workerAddress":WORKER,"workerPayment":"900000","settlementTxHash":DIGEST}]}
        value = f"{900000:064x}"
        logs = [
            {"address":missions.MARKET,"topics":[missions.COMPLETE, missions.TASK_ID, missions._topic(sources.WALLET), missions._topic(WORKER)],"data":"0x"+value+"0"*64},
            {"address":missions.OUSD,"topics":[missions.TRANSFER, missions._topic(missions.MARKET), missions._topic(WORKER)],"data":"0x"+value},
        ]
        receipt = {"status":"0x1", "transactionHash":DIGEST, "blockHash":BLOCK, "blockNumber":"0x10", "logs":logs}
        return task, receipt

    def read_payout(self, receipt, finalized="0x11", canonical=BLOCK):
        def rpc(chain, method, params):
            self.assertEqual(chain, 4217)
            if method == "eth_chainId":
                return hex(chain)
            if method == "eth_getTransactionReceipt":
                return receipt
            if method == "eth_getBlockByNumber":
                return {"number":finalized} if params[0] == "finalized" else {"hash":canonical}
            self.fail(f"Unexpected RPC call {method}")
        return rpc

    def test_settlement_requires_award_finality_exact_payout_and_canonical_block(self):
        task, receipt = self.create_payout()
        get = Mock(return_value=task)
        self.assertEqual(missions.taskmarket(self.read_payout(receipt), get).state, "settlement_verified")
        self.assertEqual(missions.taskmarket(self.read_payout(receipt, finalized="0xf"), get).state, "awaiting_finality")
        with self.assertRaisesRegex(sources.SourceError, "canonical"):
            missions.taskmarket(self.read_payout(receipt, canonical=DIGEST), get)
        receipt["logs"][1]["address"] = missions.MARKET
        with self.assertRaisesRegex(sources.SourceError, "OUSD"):
            missions.taskmarket(self.read_payout(receipt), get)
        task.update(awards=[], awardCount=0, status="settled")
        self.assertEqual(missions.taskmarket(Mock(side_effect=AssertionError), get).state, "awaiting_award")

    def test_settlement_rejects_duplicate_payment_attribution(self):
        task, receipt = self.create_payout()
        receipt["logs"].append(receipt["logs"][0].copy())
        with self.assertRaises(sources.SourceError):
            missions.taskmarket(self.read_payout(receipt), Mock(return_value=task))

    def test_studio_waits_for_cross_mission_and_checks_chain(self):
        odyssey = {"is_active":True, "chain":{"chain_id":61999, "rpc_url":"https://studio.genlayer.com/api"},
                   "user":{"attempts_left_today":2, "current_attempt":None, "completed":["ask"]}}
        self.assertEqual(missions.studio_observation("odyssey", odyssey, {"current_attempt":None}).next_step, "review_odyssey_bench")
        self.assertEqual(missions.studio_observation("odyssey", odyssey, {"current_attempt":{}}).state, "in_flight")
        odyssey["chain"]["rpc_url"] = "https://unreviewed.invalid"
        with self.assertRaises(sources.SourceError):
            missions.studio_observation("odyssey", odyssey, {"current_attempt":None})

    def test_argue_portal_credit_requires_known_proof(self):
        observation = missions.Observation("existing_proof_verified", "review", [DIGEST])
        self.assertEqual(missions.reward_state("argue-fun", observation, [(1, "verified", 50, 0, BLOCK)]), "unverified")
        self.assertEqual(missions.reward_state("argue-fun", observation, [(1, "pending", 0, 50, DIGEST)]), "pending")
        self.assertEqual(missions.reward_state("argue-fun", observation, [(1, "verified", 50, 0, DIGEST)]), "credited")

    def test_read_client_refuses_wallet_writes_and_external_portal_paths(self):
        with self.assertRaises(ValueError):
            sources.rpc(8453, "eth_sendRawTransaction", [])
        with self.assertRaises(ValueError):
            sources.portal("fixture", "agents/tasks/example/runs/")
        with self.assertRaises(ValueError):
            sources.get_json("https://unreviewed.invalid", token="fixture")

    def test_ethpq_reconciles_existing_merge(self):
        fake = Mock(return_value={"number":260, "merged":True, "merge_commit_sha":"a"*40})
        self.assertEqual(research.status(fake).next_step, "reconcile_existing_portal_receipt")
        fake.assert_called_once_with(research.REPO + "pulls/260")

    def test_ethpq_policy_requires_a_revision_and_matching_digest(self):
        commit = "a" * 40
        policy = b'{"milestones":[{"id":"fixture-track"}]}'
        digest = hashlib.sha256(policy).hexdigest()

        def response(url):
            if url == research.REPO + "commits/main":
                return {"sha": commit}
            self.assertTrue(url.endswith("?ref=" + commit))
            payload = json.dumps({"id":"verified-ethereum","policy":{"sha256":digest}}).encode() if "open.json" in url else policy
            return {"encoding":"base64", "content":base64.b64encode(payload).decode()}

        self.assertEqual(research.current_policy(response)["milestones"], ["fixture-track"])
        policy = b'{"milestones":[]}'
        with self.assertRaisesRegex(sources.SourceError, "digest mismatch"):
            research.current_policy(response)


if __name__ == "__main__":
    unittest.main()
