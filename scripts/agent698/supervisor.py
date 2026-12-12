"""Hourly research admission, fenced SQLite jobs and bounded read-only polling."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from research.ethpq import v2_decoder
from . import cli_observer
from .coordination import CoordinationError, Coordinator

REGISTRY = json.loads(Path(__file__).with_name("research_capabilities.json").read_text())
VERIFY = REGISTRY["capabilities"]["ml-dsa-bit-unpack"]
UPSTREAM = REGISTRY["capabilities"]["existing-upstream-status"]
CRONS = ("29 * * * *", "53 * * * *")
TERMINAL = {"COMPLETE", "REJECTED", "BLOCKED"}
TRANSITIONS = {
    "DISCOVERED": {"READY", "WAITING_EXTERNAL", "BLOCKED"},
    "READY": {"LEASED", "BLOCKED"},
    "LEASED": {"RUNNING", "RETRY_AT", "WAITING_EXTERNAL", "BLOCKED"},
    "RUNNING": {"WAITING_EXTERNAL", "RETRY_AT", "VERIFIED", "REJECTED", "BLOCKED"},
    "WAITING_EXTERNAL": {"LEASED", "BLOCKED"},
    "RETRY_AT": {"LEASED", "READY", "BLOCKED"},
    "VERIFIED": {"COMPLETE", "BLOCKED"},
}
ATTEMPT_LIMIT = 2
DAILY_EXPERIMENT_LIMIT = 8
SHA = re.compile(r"[0-9a-f]{40}")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def attribution(event, cron, created, now):
    if event not in {"schedule", "workflow_dispatch", "push"}:
        raise ValueError("untrusted_event")
    arrival = datetime.fromisoformat(created)
    if arrival.utcoffset() != timedelta(0) or not 0 <= now - int(arrival.timestamp()) <= 1800:
        raise ValueError("stale_arrival")
    minute = arrival.replace(second=0, microsecond=0)
    trigger = event
    if event == "schedule":
        if cron not in CRONS:
            raise ValueError("untrusted_cron")
        nominal = minute.replace(minute=int(cron.split()[0]))
        if nominal > arrival:
            nominal -= timedelta(hours=1)
        if arrival - nominal > timedelta(minutes=30):
            raise ValueError("late_arrival")
        minute, trigger = nominal, ("primary" if cron == CRONS[0] else "fallback")
    return int(minute.timestamp()) // 3600, trigger


def initialize(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS v2_jobs(
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, target TEXT NOT NULL, spec TEXT NOT NULL,
        state TEXT NOT NULL, lease_owner TEXT, lease_until INTEGER, attempts INTEGER NOT NULL DEFAULT 0,
        next_poll_at INTEGER NOT NULL DEFAULT 0, priority INTEGER NOT NULL, last_observation TEXT,
        evidence_hash TEXT, next_action TEXT NOT NULL
      );
      CREATE TABLE IF NOT EXISTS v2_journal(
        seq INTEGER PRIMARY KEY, job TEXT NOT NULL, at INTEGER NOT NULL, old TEXT, revised TEXT NOT NULL,
        owner TEXT, evidence_hash TEXT
      );
    """)


def create(db, key, kind, target, spec, priority, now, *, ready=False):
    with db:
        row = db.execute("""INSERT OR IGNORE INTO v2_jobs
                         (id,kind,target,spec,state,priority,next_action)
                         VALUES (?,?,?,?,'DISCOVERED',?,'validate_admission')""",
                         (key, kind, target, canonical(spec), priority))
        if row.rowcount:
            db.execute("INSERT INTO v2_journal (job,at,revised) VALUES (?,?,'DISCOVERED')", (key, now))
    if ready:
        transition(db, key, "DISCOVERED", "READY", now, action="acquire_lease")


def transition(db, key, old, new, now, *, owner=None, lease=None, due=0, evidence=None, action):
    if new not in TRANSITIONS.get(old, ()):
        raise ValueError("invalid_transition")
    evidence_hash = digest(evidence) if evidence is not None else None
    with db:
        update = db.execute("""
          UPDATE v2_jobs SET state=?, lease_owner=?, lease_until=?, attempts=attempts+?,
            next_poll_at=?, last_observation=COALESCE(?,last_observation), evidence_hash=COALESCE(?,evidence_hash),
            next_action=?
          WHERE id=? AND state=? AND (
            state NOT IN ('LEASED','RUNNING','VERIFIED') OR
            ((lease_owner=? AND lease_until>?) OR (lease_until<=? AND ?='RETRY_AT'))
          )
        """, (new, owner if new in {"LEASED","RUNNING","VERIFIED"} else None,
              lease if new in {"LEASED","RUNNING","VERIFIED"} else None,
              int(new == "RUNNING"), due, canonical(evidence) if evidence is not None else None,
              evidence_hash, action, key, old, owner, now, now, new))
        if update.rowcount != 1:
            return False
        db.execute("INSERT INTO v2_journal (job,at,old,revised,owner,evidence_hash) VALUES (?,?,?,?,?,?)",
                   (key, now, old, new, owner, evidence_hash))
    return True


def recover(db, now):
    changed = 0
    for key, state, attempts, kind in db.execute(
        "SELECT id,state,attempts,kind FROM v2_jobs WHERE state IN ('LEASED','RUNNING') AND lease_until<=?",
        (now,),
    ).fetchall():
        # Hold interrupted experiments for reconciliation. External reads retain their original ID.
        delay = 60 + int(hashlib.sha256(key.encode()).hexdigest()[:2], 16) % 31
        status = "RETRY_AT"
        action = "repeat_original_read" if kind == "poll" else "review_interrupted_experiment"
        changed += transition(db, key, state, status, now, due=now + delay,
                              evidence={"state":"interrupted","attempts":attempts}, action=action)
    return changed


def poll_pr(number, runner=cli_observer.run):
    if number not in UPSTREAM["ids"]:
        raise ValueError("unregistered_external_id")
    keep = {"PATH", "LANG", "GH_TOKEN", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "SSL_CERT_FILE"}
    env = {key: value for key, value in os.environ.items() if key in keep}
    env.update(GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    fields = "number,state,headRefOid,statusCheckRollup"
    result = runner(["gh","pr","view",str(number),"--repo",UPSTREAM["repository"],"--json",fields],
                    timeout=UPSTREAM["timeout_seconds"], env=env, limit=100_000)
    if result.exit_code:
        folded = result.output.lower()
        code = "rate_limited" if "rate limit" in folded or "http 429" in folded else "cli_failed"
        return {"state":code,"exit":result.exit_code,"duration_ms":result.duration_ms}
    row = json.loads(result.output)
    if not isinstance(row, dict):
        raise ValueError("invalid_external_result")
    checks = row.get("statusCheckRollup")
    if (row.get("number") != number or row.get("state") not in {"OPEN","MERGED","CLOSED"}
            or not isinstance(row.get("headRefOid"), str) or not SHA.fullmatch(row["headRefOid"])
            or not isinstance(checks, list)):
        raise ValueError("invalid_external_result")
    proofs = {check.get("conclusion") for check in checks if isinstance(check, dict)
              and check.get("name") == "open-mathematics/preflight" and isinstance(check.get("conclusion"), str)}
    known = {"SUCCESS":"passed","FAILURE":"failed","CANCELLED":"cancelled"}
    return {"state":row["state"],"head_sha":row["headRefOid"],
            "preflight":known.get(next(iter(proofs)), "pending") if len(proofs) == 1 else "unavailable",
            "exit":result.exit_code,"duration_ms":result.duration_ms}


def poll_due(db, owner, now, *, poll=poll_pr):
    observations = []
    for number in UPSTREAM["ids"]:
        key = f"pr:{number}"
        create(db, key, "poll", UPSTREAM["repository"], {"external_id":number,"capability":"existing-upstream-status"}, 0, now)
        transition(db, key, "DISCOVERED", "WAITING_EXTERNAL", now, action="poll_existing_pr")
        state, due, attempts = db.execute("SELECT state,next_poll_at,attempts FROM v2_jobs WHERE id=?", (key,)).fetchone()
        if state not in {"WAITING_EXTERNAL","RETRY_AT"} or due > now:
            continue
        if not transition(db,key,state,"LEASED",now,owner=owner,lease=now+90,action="poll_existing_pr"):
            continue
        if not transition(db,key,"LEASED","RUNNING",now,owner=owner,lease=now+90,action="poll_existing_pr"):
            continue
        try:
            report = poll(number)
        except (ValueError,OSError,subprocess.TimeoutExpired):
            report = {"state":"poll_unavailable"}
        failed = report["state"] not in {"OPEN","CLOSED","MERGED"}
        # Keep the original ID. Time and hash-derived jitter control the next read.
        delay = min(21600, 900 * (2 ** min(attempts, 4))) if failed else 4*3600
        due = now+delay+number%59
        state = "RETRY_AT" if failed else "WAITING_EXTERNAL"
        transition(db,key,"RUNNING",state,now,owner=owner,due=due,evidence=report,action="poll_existing_pr")
        observations.append({"pr":number,**report,"next_poll_at":due})
    return observations


def register_candidate(db,name,target,hypothesis,source,compiler,frontier,now,*,priority):
    from .outcome_worker import BASIS, eligible_frontier

    if not eligible_frontier(frontier,target):
        return
    record = frontier.get("accepted_record")
    if not isinstance(record,str) or not re.fullmatch(r"pr-[1-9]\d{0,5}-[0-9a-f]{12}-[0-9a-f]{12}",record):
        return
    source_sha = hashlib.sha256(source.encode()).hexdigest()
    spec = {"tool":name,"target":target,"goal":"reduce_qualified_exec_gas",
            "frontier":record,"cutoff":frontier["cutoff"],"policy":VERIFY["checker_revision"],
            "hypothesis":hypothesis,"source_sha256":source_sha,"compiler":compiler,
            "dependencies":[VERIFY["upstream_commit"]] if target == v2_decoder.TARGET else [BASIS],
            "budget":{"seconds":VERIFY["timeout_seconds"],"memory_mib":VERIFY["memory_mib"]}}
    key = digest(spec)
    # New evidence may improve qualification, but it does not justify repeating identical source.
    historical = db.execute("SELECT 1 FROM v2_jobs WHERE kind='experiment' AND json_extract(spec,'$.source_sha256')=? AND id<>?",
                            (source_sha,key)).fetchone()
    if not historical:
        create(db,key,"experiment",target,spec,priority,now,ready=True)


def register_experiments(db, frontier, now, preferred=None):
    from .outcome_worker import candidate_config

    for name,family in v2_decoder.JOBS.items():
        source,compiler=candidate_config(name,v2_decoder.TARGET,None)
        register_candidate(db,name,v2_decoder.TARGET,family,source,compiler,frontier,now,
                           priority=20 if family == preferred else 10)


def execute_ready(db, frontiers, owner, now, execute, lease_check, *, deadline=None, reserve_intent=None):
    deadline = now + 600 if deadline is None else deadline
    day_start = now - now % 86400
    used = db.execute("SELECT count(*) FROM v2_journal j JOIN v2_jobs v ON v.id=j.job "
                      "WHERE j.revised='RUNNING' AND v.kind='experiment' AND j.at>=?", (day_start,)).fetchone()[0]
    results = []
    rows = db.execute("""SELECT id,spec,state,attempts FROM v2_jobs WHERE kind='experiment'
                        AND state IN ('READY','RETRY_AT') AND next_poll_at<=?
                        ORDER BY priority DESC,attempts,id""", (now,)).fetchall()
    for key, serial, state, attempts in rows:
        current = max(now, int(time.time()))
        spec = json.loads(serial)
        if attempts > 0:
            # Review interrupted attempts and avoid repeating a run whose outcome was never recorded.
            if state == "RETRY_AT":
                transition(db,key,state,"BLOCKED",current,action="review_interrupted_experiment")
            continue
        if len(results) >= ATTEMPT_LIMIT or used + len(results) >= DAILY_EXPERIMENT_LIMIT:
            break
        frontier = frontiers.get(spec["target"])
        if not frontier or spec["frontier"] != frontier.get("accepted_record") or spec["cutoff"] != frontier.get("cutoff"):
            transition(db,key,state,"BLOCKED",current,action="revalidate_changed_frontier")
            continue
        if current+VERIFY["timeout_seconds"]+20 > deadline or not lease_check():
            break
        if reserve_intent is not None:
            reservation = reserve_intent(spec["source_sha256"])
            if reservation == "experiment_in_doubt":
                transition(db,key,state,"BLOCKED",current,action="reconcile_durable_experiment_intent")
                continue
            if reservation != "reserved":
                break
        if not transition(db,key,state,"LEASED",current,owner=owner,lease=deadline,action="compile_and_check"):
            continue
        if not transition(db,key,"LEASED","RUNNING",current,owner=owner,lease=deadline,action="compile_and_check"):
            continue
        try:
            status, report = execute(spec["tool"],spec["target"],frontier)
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
            status,report="infra_failed",{"failure":"runner_execution_error"}
        current = max(now,int(time.time()))
        destination = "VERIFIED" if status == "proof_ready" else "REJECTED" if status == "screened_out" else "BLOCKED"
        action = {"VERIFIED":"review_official_submission","REJECTED":"select_distinct_hypothesis",
                  "BLOCKED":"review_failure_before_retry"}[destination]
        kept = {"state":status, "hypothesis":spec["hypothesis"],"job":spec["tool"],"target":spec["target"],
                **{k:report[k] for k in ("candidate_gas","runtime_bytes","frontier_cutoff","target_byte_limit",
                   "bytecode_sha256","source_sha256","compiler_config_sha256","compiler_binary_sha256",
                   "failure","corpus_cases","local_cases","duration_ms","verifier_ms") if k in report}}
        if transition(db,key,"RUNNING",destination,current,owner=owner,lease=deadline,evidence=kept,action=action):
            results.append(kept)
    return results


def admission(args):
    try:
        if args.mode == "admit":
            hour, trigger = attribution(os.environ["GITHUB_EVENT_NAME"], args.cron,args.created,int(time.time()))
            state = Coordinator().request("research-admit",hour=hour)
            return {**state,"hour":hour,"trigger":trigger}
        return Coordinator().request("research-finish",hour=args.hour)
    except CoordinationError:
        return {"state":"coordinator_unavailable"}
    except (ValueError,KeyError) as error:
        return {"state":"unattributable","reason":str(error) if isinstance(error,ValueError) else "missing_event"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("admit","finish"))
    p.add_argument("--hour",type=int)
    p.add_argument("--cron")
    p.add_argument("--created")
    print(canonical(admission(p.parse_args())))


if __name__ == "__main__":
    main()
