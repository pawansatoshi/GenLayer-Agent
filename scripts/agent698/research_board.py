"""Reconcile the official ETHPQ activity index against the wallet-bound archive."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from .opportunities import TRACKS
from .sources import ADDRESS


def rank(activity, archive):
    people = defaultdict(lambda: {"accepted": 0, "decided": 0, "research_points": 0, "wallets": set()})
    missing = 0
    for track in TRACKS:
        indexed, official = activity["tracks"][track], archive["tracks"][track]
        if (not indexed.get("ledger") or not indexed.get("policy") or
                any(indexed.get(key) != official.get(key) for key in ("ledger", "policy"))):
            raise ValueError("Research ledger mismatch")
        rows = official["rows"]
        by_id = {row.get("id"):row for row in rows}
        if len(by_id) != len(rows):
            raise ValueError("Duplicate archive records")
        seen = set()
        for item in indexed["rows"]:
            key = item.get("id")
            if key in seen:
                raise ValueError("Duplicate activity records")
            seen.add(key)
            if item.get("season0") is not False or item.get("final") is not True:
                continue
            row = by_id.get(key, {})
            author = item.get("author")
            if (not isinstance(author, str) or not re.fullmatch(r"[1-9][0-9]*", author) or
                    str(row.get("githubAuthorId")) != author or row.get("status") not in {"credited", "rejected"}):
                missing += 1
                continue
            wallet = row.get("wallet")
            if not isinstance(wallet, str) or not ADDRESS.fullmatch(wallet):
                missing += 1
                continue
            person = people[author]
            person["decided"] += 1
            if row["status"] == "credited":
                points = row.get("authorPoints")
                if not isinstance(points, str) or not re.fullmatch(r"[0-9]{1,20}", points):
                    raise ValueError("Invalid official wallet credit")
                person["accepted"] += 1
                person["research_points"] += int(points)
                person["wallets"].add(wallet.lower())
    board = [{"github_id":author, "accepted":row["accepted"], "decided":row["decided"],
              "research_points":row["research_points"], "wallets":len(row["wallets"])} for author,row in people.items()]
    board.sort(key=lambda row:(-row["accepted"],-row["research_points"],-row["accepted"]/row["decided"],row["github_id"]))
    return {"observed_at":activity["checkedAt"], "unmatched_finalized_records":missing, "rows":board}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("activity", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(rank(json.loads(args.activity.read_text()),json.loads(args.archive.read_text())),indent=2))


if __name__ == "__main__":
    main()
