import unittest

from scripts.agent698.research_board import TRACKS, rank


class ResearchBoardTests(unittest.TestCase):
    def test_requires_matching_wallet_bound_final_records_and_excludes_calibration(self):
        activity = {"checkedAt":"2026-12-09T04:02:30Z", "tracks":{}}
        archive = {"tracks":{}}
        for track in TRACKS:
            activity["tracks"][track] = {"ledger":"l", "policy":"p", "rows":[]}
            archive["tracks"][track] = {"ledger":"l", "policy":"p", "rows":[]}
        indexed = activity["tracks"]["pq-ratchets"]["rows"]
        official = archive["tracks"]["pq-ratchets"]["rows"]
        for key, author, archived, state, points in (("a","10",False,"credited","900"),
                 ("b","10",False,"rejected","0"),("c","20",True,"credited","1000")):
            indexed.append({"id":key,"author":author,"season0":archived,"final":True})
            official.append({"id":key,"githubAuthorId":author,"status":state,"authorPoints":points,"wallet":"0x"+"a1"*20})
        indexed.append({"id":"missing","author":"10","season0":False,"final":True})
        self.assertEqual(rank(activity,archive)["rows"],[{"github_id":"10","accepted":1,"decided":2,"research_points":900,"wallets":1}])
        self.assertEqual(rank(activity,archive)["unmatched_finalized_records"],1)
        indexed.append(indexed[0])
        with self.assertRaisesRegex(ValueError,"Duplicate activity"):
            rank(activity,archive)
