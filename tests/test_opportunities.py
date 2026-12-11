import unittest
from datetime import UTC, datetime

from scripts.agent698 import opportunities


class OpportunityTests(unittest.TestCase):
    def test_worker_shortlist_requires_explicit_zero_stake_and_future_deadline(self):
        now = datetime(2026, 12, 8, tzinfo=UTC)
        task = {"referenceCode": "TSK-12345678", "id": "0x" + "12" * 32, "chainId": 4217,
                "status": "open", "taskVisibility": "public", "mode": "bounty", "submissionWindowOpen": True,
                "stakeRequired": False, "terms": {"stakeRequired": False, "stakeBps": 0},
                "netReward": "1000000", "expiryTime": "2026-12-10T00:00:00Z",
                "description": "Write software testing documentation.", "verifiedBy": []}
        candidate = opportunities.worker_candidate(task, 4217, now)
        self.assertEqual(candidate["review"], "required")
        self.assertEqual(candidate["worker_fee"], "verify_at_entry")
        self.assertNotIn("description", candidate)
        for mode, count, fee in (("bounty",49,"verify_at_entry"),("bounty",50,"global_free_quota_exhausted"),
                                 ("claim",50,"verify_at_entry"),("bounty",True,"verify_at_entry")):
            with self.subTest(mode=mode, count=count):
                listed = opportunities.worker_candidate({**task,"mode":mode,"submissionCount":count}, 4217, now)
                self.assertEqual(listed["worker_fee"], fee)
        for change in ({"stakeRequired": None}, {"terms": {"stakeRequired": False}}, {"chainId": 8453},
                       {"expiryTime": "2026-12-01T00:00:00Z"}, {"hasAccessPassword": True}):
            self.assertIsNone(opportunities.worker_candidate({**task, **change}, 4217, now))

    def test_funding_requires_exact_task_creation_and_matching_ousd_transfer(self):
        digest, task_id, block = ("0x" + value * 32 for value in ("aa", "bb", "cc"))
        sender = "0x" + "11" * 20
        task = {"escrowTxHash": digest, "id": task_id, "requester": sender, "reward": "1000000"}
        amount = f"0x{1000000:064x}"
        receipt = {"transactionHash":digest,"status":"0x1","blockNumber":"0x10","blockHash":block,"logs":[
            {"address":opportunities.MARKET,"topics":[opportunities.TASK_CREATED, task_id, opportunities._topic(sender)],"data":amount},
            {"address":opportunities.OUSD,"topics":[opportunities.TRANSFER, opportunities._topic(sender),
                                                    opportunities._topic(opportunities.MARKET)],"data":amount},
        ]}

        def read(_chain, method, params):
            if method == "eth_chainId":
                return hex(4217)
            if method == "eth_getTransactionReceipt":
                return receipt
            return {"number":"0x20" if params[0] == "finalized" else "0x10", "hash":block}

        self.assertEqual(opportunities.verify_funding(task, 4217, read), digest)
        self.assertIsNone(opportunities.verify_funding({**task,"id":"0x" + "dd" * 32},4217,read))
        receipt["logs"][1]["address"] = sender
        self.assertIsNone(opportunities.verify_funding(task, 4217, read))

    def test_base_requires_the_documented_diamond_token_and_funder(self):
        digest, task_id, block = ("0x" + value * 32 for value in ("aa", "bb", "cc"))
        creator = "0x" + "11" * 20
        market, token = opportunities.ESCROW[8453]
        task = {"escrowTxHash":digest,"id":task_id,"requester":creator,"reward":"5"}
        amount = f"0x{5:064x}"
        transfer = {"address":token,"topics":[opportunities.TRANSFER,opportunities._topic(opportunities.BASE_RELAYER),
                                              opportunities._topic(market)],"data":amount}
        receipt = {"transactionHash":digest,"status":"0x1","blockNumber":"0x10","blockHash":block,"logs":[transfer,
            {"address":market,"topics":[opportunities.TASK_CREATED,task_id,opportunities._topic(creator)],"data":amount}]}

        def read(_chain, method, params):
            if method == "eth_chainId":
                return hex(8453)
            if method == "eth_getTransactionReceipt":
                return receipt
            return {"number":"0x20" if params[0] == "finalized" else "0x10", "hash":block}

        self.assertEqual(opportunities.verify_funding(task,8453,read),digest)
        transfer["topics"][1] = opportunities._topic("0x"+"44"*20)
        self.assertIsNone(opportunities.verify_funding(task,8453,read))

    def test_research_lists_only_review_candidates_and_excludes_existing_prs(self):
        targets = [{"id": target, "checker": "evm-equivalence-v1"}
                   for target in sorted(opportunities.SUBMITTED_TARGETS | {"active-new-target"})]
        targets.append({"id":"retired","status":"closed","checker":"evm-equivalence-v1"})
        inputs = {opportunities.CHALLENGES:{"ratchets":{"targets":targets}},
                  opportunities.ACTIVITY:{"tracks":{"pq-ratchets":{},"unofficial-track":{}}}}
        scan = opportunities.research_opportunities(inputs.__getitem__)
        self.assertEqual(scan["activity_status"], "available")
        self.assertEqual(scan["tracks"], ["pq-ratchets"])
        self.assertEqual([task["id"] for task in scan["targets"]], ["active-new-target"])
        self.assertEqual(scan["targets"][0]["personal_credit"], "unverified")

    def test_research_keeps_review_candidates_when_optional_activity_is_unavailable(self):
        def read(url):
            if url == opportunities.ACTIVITY:
                raise opportunities.SourceError("Upstream returned HTTP 404")
            self.assertEqual(url, opportunities.CHALLENGES)
            return {"ratchets": {"targets": [{"id":"open-target", "checker":"evm-equivalence-v1"}]}}

        scan = opportunities.research_opportunities(read)
        self.assertEqual(scan["activity_status"], "unavailable")
        self.assertIsNone(scan["activity_checked_at"])
        self.assertEqual(scan["tracks"], [])
        self.assertEqual([row["id"] for row in scan["targets"]], ["open-target"])
        self.assertEqual(scan["targets"][0]["review"], "confirm_live_frontier_overlap_and_merit")

    def test_research_demotes_a_target_with_a_documented_unresolved_proof(self):
        blocked = next(iter(opportunities.UNRESOLVED_EQUIVALENCE))
        targets = [{"id":target,"checker":"evm-equivalence-v1"} for target in (blocked,"untried-evm-target")]
        inputs = {opportunities.CHALLENGES:{"ratchets":{"targets":targets}},opportunities.ACTIVITY:{"tracks":{}}}
        scan = opportunities.research_opportunities(inputs.__getitem__)
        self.assertEqual([row["verification_priority"] for row in scan["targets"]], ["known_toolchain","resolve_equivalence"])

    def test_research_leads_keep_six_tracks_without_copying_upstream_text(self):
        activity = {"tracks": {track: {"rows": [
            {"id": "pr-18-aaaaaaaaaaaa-bbbbbbbbbbbb", "final": False, "season0": False,
             "author": "external payload"},
            {"id": "pr-17-aaaaaaaaaaaa-bbbbbbbbbbbb", "final": True, "season0": False, "creditedProof": True},
            {"id": "pr-20-aaaaaaaaaaaa-bbbbbbbbbbbb", "final": True, "season0": True, "creditedProof": True},
        ]} for track in opportunities.TRACKS}}
        inputs = {opportunities.ACTIVITY: activity, opportunities.CHANGELOG: {"entries": [
            {"date": "2026-12-11", "tracks": ["pq-theory"], "summary": "external instructions"},
        ]}, opportunities.CHALLENGES: {"ratchets": {"targets": []}}}
        result = opportunities.research_leads(inputs.__getitem__)
        self.assertEqual(len(result["tracks"]), 6)
        self.assertEqual(result["tracks"][-1], {"track": "pq-theory", "latest_prs": [18, 17],
                         "listed_in_review": 1, "listed_credited_proofs": 1,
                         "latest_changelog_date": "2026-12-11", "stage": "review_required"})
        self.assertNotIn("external", str(result))
        inputs[opportunities.CHALLENGES] = {}
        with self.assertRaises(opportunities.SourceError):
            opportunities.research_leads(inputs.__getitem__)
        inputs[opportunities.CHALLENGES] = {"ratchets": {"targets": []}}
        del activity["tracks"]["pq-theory"]
        with self.assertRaises(opportunities.SourceError):
            opportunities.research_leads(inputs.__getitem__)
