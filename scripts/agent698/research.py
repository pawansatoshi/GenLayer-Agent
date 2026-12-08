"""Prepare reproducible, unsigned ETHPQ preflight records for owner review."""

import base64
import hashlib
import json
import os
import subprocess  # nosec B404
import tempfile
from pathlib import Path

from .missions import Observation
from .sources import SourceError, get_json

REPO = "https://api.github.com/repos/MuncleUscles/verified-ethereum/"
CANDIDATE = "research/submissions/leanda-membership-prefix-sharing.json"
NOTE = "research/notes/leanda-membership-prefix-sharing.md"
CHECKER = "research/ethpq/leanda-prefix-check.cpp"
CREDITED_PR = 260


def upstream_json(url):
    return get_json(url, github_token=os.environ.get("GH_TOKEN") or None)


def current_policy(get=upstream_json):
    commit = get(REPO + "commits/main").get("sha", "")
    if len(commit) != 40 or any(char not in "0123456789abcdef" for char in commit):
        raise SourceError("Official policy revision unavailable")

    def content(path):
        row = get(REPO + f"contents/.open-math/{path}?ref={commit}")
        if row.get("encoding") != "base64":
            raise SourceError("Official policy content unavailable")
        return base64.b64decode(row["content"])

    descriptor = json.loads(content("open.json"))
    policy = content("open-policy.json")
    checksum = hashlib.sha256(policy).hexdigest()
    if descriptor.get("id") != "verified-ethereum" or descriptor.get("policy", {}).get("sha256") != checksum:
        raise SourceError("Official research policy digest mismatch")
    milestones = json.loads(policy)["milestones"]
    return {"revision": commit, "digest": checksum, "milestones": [row["id"] for row in milestones]}


def upstream(get=upstream_json):
    pr = get(REPO + f"pulls/{CREDITED_PR}")
    if pr.get("number") != CREDITED_PR or type(pr.get("merged")) is not bool:
        raise SourceError("Prior contribution could not be verified")
    return pr


def status(get=upstream_json):
    pr = upstream(get)
    if pr["merged"]:
        return Observation("contribution_merged", "reconcile_existing_portal_receipt", [CREDITED_PR, pr.get("merge_commit_sha")])
    return Observation("review_required", "recheck_existing_contribution", CREDITED_PR)


def preflight(root, get=upstream_json):
    root = Path(root).resolve()
    pr = upstream(get)
    changed = get(REPO + f"pulls/{CREDITED_PR}/files")
    if not isinstance(changed, list) or not {NOTE, CANDIDATE}.issubset({file.get("filename") for file in changed}):
        raise SourceError("Existing contribution does not match the local candidate")
    candidate = json.loads((root / CANDIDATE).read_text(encoding="utf-8"))
    if (candidate.get("schema_version"), candidate.get("problem"), candidate.get("kind"),
            (candidate.get("evidence") or {}).get("artifact_path")) != (3, "verified-ethereum", "research-note", NOTE):
        raise SourceError("Research candidate schema or artifact mismatch")
    policy = current_policy(get)
    with tempfile.TemporaryDirectory() as staging:
        binary = Path(staging) / "check"
        try:
            # The compiler, input file and argument list are fixed. No upstream text is executed.
            subprocess.run(["/usr/bin/g++", "-O2", "-std=c++17", str(root / CHECKER), "-o", str(binary)],  # nosec B603
                           check=True, timeout=60)
            subprocess.run([str(binary)], check=True, timeout=40, stdout=subprocess.PIPE, text=True)  # nosec B603
        except subprocess.SubprocessError as error:
            raise SourceError("Research checker failed to reproduce the result") from error
    return {"source_pr": CREDITED_PR, "upstream_head": pr.get("head", {}).get("sha"),
            "state": "already_merged" if pr["merged"] else "existing_contribution_pending",
            "files": {path: hashlib.sha256((root / path).read_bytes()).hexdigest() for path in (CANDIDATE, NOTE, CHECKER)},
            "reproduced": True, "current_policy": policy,
            "next": "reconcile_credit" if pr["merged"] else "review_existing_pr"}
