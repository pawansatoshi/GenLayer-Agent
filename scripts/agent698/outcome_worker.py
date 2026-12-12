"""Persistent, bounded research decisions. No credential use or external writes."""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from research.ethpq import outcome_jobs as jobs
from .sources import get_json, SourceError
from . import cli_observer, supervisor
from .coordination import CoordinationError, Coordinator

PIN = "2721681181c33ead8a4f251b5c167d7055a16a0c"
# The previous official revision has the same ratchet tree and runtime image.
CHECKER_PINS = (PIN, "d650601451e51ac9cd04687b176544531d5d32d5")
IMAGE = "ghcr.io/muncleuscles/open-math-ratchet-v1@sha256:71dc4879cd4f5615ee540b8b24b3653e59b26a71decb982d15d7528c8ccdaf10"
BASIS = "743ffbfb0589e4182625d4a95d8ec6323f52285b2fd8d414fd0d2a53244dc1a2"
MAX_PER_RUN = 4
MAX_DAILY = 8
MAX_TARGET_DAILY = 4
TERMINAL = {"proof_ready", "screened_out", "proof_timeout", "proof_failed", "local_failed", "retired"}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS outcome_jobs(
        job TEXT PRIMARY KEY, target TEXT NOT NULL, state TEXT NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0, checked_at INTEGER, report TEXT)""")
    db.execute("CREATE TABLE IF NOT EXISTS outcome_cycles(day TEXT PRIMARY KEY, started_at INTEGER NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS outcome_days(day TEXT PRIMARY KEY, attempts INTEGER NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS outcome_target_days(day TEXT,target TEXT,attempts INTEGER NOT NULL,PRIMARY KEY(day,target))")
    for name,target in jobs.JOBS.items():
        db.execute("INSERT OR IGNORE INTO outcome_jobs(job,target,state) VALUES(?,?,'queued')",(name,target))
    db.commit()


def eligible_frontier(row,target):
    return (isinstance(row,dict) and row.get("target")==target and row.get("scope")=="latest-final"
            and type(row.get("cutoff")) is int and 0<row["cutoff"]<1_000_000
            and type(row.get("best_gas")) is int and row["best_gas"]>row["cutoff"]
            and type(row.get("observed_epoch")) is int
            and 0 <= int(time.time())-row["observed_epoch"] <= 900)


def choose(db,frontiers,now,day):
    used=db.execute("SELECT attempts FROM outcome_days WHERE day=?",(day,)).fetchone()
    if used and used[0]>=MAX_DAILY:
        return None
    rows=db.execute("SELECT job,target,state,attempts,checked_at FROM outcome_jobs ORDER BY attempts,job")
    candidates=[]
    ready=set()
    for target,details in db.execute("SELECT target,report FROM outcome_jobs WHERE state='proof_ready'"):
        report=json.loads(details or "{}")
        qualification=ready_qualification(report,target,frontiers.get(target))
        if qualification not in {"frontier_superseded","proof_revalidation_required"}:
            ready.add(target)
    daily=dict(db.execute("SELECT target,attempts FROM outcome_target_days WHERE day=?",(day,)))
    history={}
    for target,report in db.execute("SELECT target,report FROM outcome_jobs WHERE report IS NOT NULL"):
        details=json.loads(report)
        gas,cutoff=details.get("candidate_gas"),details.get("frontier_cutoff")
        if type(gas) is int and type(cutoff) is int and cutoff>0:
            history[target]=min(history.get(target,1000),gas/cutoff)
    for name,target,state,attempts,checked in rows:
        if (name not in jobs.JOBS or jobs.JOBS[name]!=target or state in TERMINAL or attempts>=2
                or target in ready or daily.get(target,0)>=MAX_TARGET_DAILY):
            continue
        if state in {"running","infra_failed"} and (checked is None or now-checked<3600):
            continue
        if eligible_frontier(frontiers.get(target),target):
            candidates.append((daily.get(target,0),attempts,history.get(target,1.0),list(jobs.JOBS).index(name),name,target))
    if not candidates:
        return None
    *_,name,target=min(candidates)
    return name,target


def reserve(db,name,day,now):
    with db:
        db.execute("INSERT INTO outcome_days VALUES(?,1) ON CONFLICT(day) DO UPDATE SET attempts=attempts+1",(day,))
        db.execute("INSERT INTO outcome_target_days VALUES(?,?,1) ON CONFLICT(day,target) DO UPDATE SET attempts=attempts+1",(day,jobs.JOBS[name]))
        db.execute("UPDATE outcome_jobs SET state='running',attempts=attempts+1,checked_at=? WHERE job=?",(now,name))


def classify(report, target, frontier, source_sha):
    if not isinstance(report,dict) or report.get("target")!=target or report.get("source_sha256")!=source_sha:
        return "infra_failed"
    outcome=report.get("outcome")
    if outcome=="screened_out":
        return "screened_out"
    if outcome in {"proof_timeout","proof_failed","local_failed"}:
        return outcome
    if outcome=="proof_ready" and report.get("checker_revision") in CHECKER_PINS:
        verdict=report.get("verdict")
        if not isinstance(verdict,dict):
            return "infra_failed"
        artifact=report.get("artifact")
        if not isinstance(artifact,dict) or artifact.get("target")!=target or not isinstance(artifact.get("source"),str) or hashlib.sha256(artifact["source"].encode()).hexdigest()!=source_sha:
            return "infra_failed"
        try:
            bytecode=artifact["bytecode"]
            if not isinstance(bytecode,str) or len(bytecode)>49154 or not re.fullmatch(r"0x(?:[0-9a-f]{2})+",bytecode):
                return "infra_failed"
            runtime=bytes.fromhex(bytecode[2:])
            cap=report.get("target_byte_limit")
            if not runtime or (cap is not None and (type(cap) is not int or len(runtime)>cap)):
                return "infra_failed"
            digest=hashlib.sha256(runtime).hexdigest()
        except (KeyError,ValueError,TypeError,AttributeError):
            return "infra_failed"
        if (digest==report.get("bytecode_sha256") and verdict.get("result")=="pass" and verdict.get("target")==target
            and verdict.get("checker")=="evm-equivalence-v1"
            and verdict.get("metric")=="exec_gas"
            and verdict.get("bytecode_sha256")==report.get("bytecode_sha256")
            and type(verdict.get("metric_value")) is int
            and 0<verdict["metric_value"]<=frontier["cutoff"]):
            return "proof_ready"
    return "infra_failed"


def ready_qualification(report, target, frontier):
    if not eligible_frontier(frontier,target):
        return "frontier_unavailable"
    verdict=report.get("verdict")
    if not isinstance(verdict,dict) or report.get("checker_revision") not in CHECKER_PINS:
        return "proof_revalidation_required"
    gas=verdict.get("metric_value")
    if type(gas) is int and gas>frontier["cutoff"]:
        return "frontier_superseded"
    if classify(report,target,frontier,report.get("source_sha256"))!="proof_ready":
        return "invalid_evidence"
    return "review_ready"


def candidate_config(name,target,baseline):
    hypothesis,optimize=jobs.candidate_source(name)
    if target==jobs.COSET:
        raw=baseline.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=BASIS:
            raise ValueError("Pinned coset scaffold differs")
        old=json.loads(raw)
        if old["target"]!=target:
            raise ValueError("Wrong scaffold target")
        before,rest=old["source"].split("function pcl(a, B) -> acc {",1)
        _,after=rest.split("}",1)
        source=before+hypothesis+after
        compiler={**old["compiler"],"optimize":optimize}
    else:
        source=hypothesis
        compiler={"language":"Yul","optimize":optimize,"optimize_runs":200,"via_ir":False}
    return source,compiler


def run_job(root,name,target,frontier,baseline):
    jobdir=root/name
    jobdir.mkdir(mode=0o755,exist_ok=True)
    jobdir.chmod(0o755)  # The isolated non-root checker must traverse the bind mount.
    count=jobs.candidate_selfcheck(name)
    source,compiler=candidate_config(name,target,baseline)
    source_sha=hashlib.sha256(source.encode()).hexdigest()
    compiler_sha=hashlib.sha256(json.dumps(compiler,sort_keys=True).encode()).hexdigest()
    request={"target":target,"source":source,"compiler":compiler,"frontier":frontier,"source_sha256":source_sha}
    (jobdir/"request.json").write_text(json.dumps(request))
    (jobdir/"request.json").chmod(0o644)
    container="agent698-outcome-"+name
    command=["docker","run","--rm","--name",container,"--network","none","--read-only",
        "--cap-drop","ALL","--security-opt","no-new-privileges","--user","65534:65534",
        "--memory","2g","--cpus","2","--pids-limit","64","--tmpfs","/tmp:rw,nosuid,nodev,size=64m,mode=1777",
        "--env","PYTHONPATH=/trusted","--volume",str(Path(".proof-tools/ratchet").resolve())+":/trusted/ratchet:ro",
        "--volume",str(Path("research/ethpq/outcome_check.py").resolve())+":/check.py:ro",
        "--volume",str(jobdir.resolve())+":/input:ro",IMAGE,"python3","-B","/check.py"]
    failure=None
    started=time.monotonic()
    try:
        result=cli_observer.run(command,timeout=155,
                                env={key:value for key,value in os.environ.items()
                                     if key in {"PATH","LANG","DOCKER_HOST","DOCKER_CONTEXT","DOCKER_CONFIG","XDG_RUNTIME_DIR"}})
        if result.exit_code:
            failure="runner_killed" if result.exit_code==137 else "runner_failed"
        report=json.loads(result.output) if result.exit_code==0 else {}
    except subprocess.TimeoutExpired:
        failure,report="runner_timeout",{}
    except (ValueError,OSError):
        failure,report="runner_output_unavailable",{}
    finally:
        try:
            subprocess.run(["docker","rm","-f",container],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=False)
        except (OSError,subprocess.TimeoutExpired):
            pass
    if not isinstance(report,dict):
        report={}
        failure="runner_output_unavailable"
    status=classify(report,target,frontier,source_sha)
    if status=="proof_ready":
        (jobdir/"verified-candidate.json").write_text(json.dumps(report["artifact"],sort_keys=True))
    report.update({"state":status,"job":name,"target":target,"source_sha256":source_sha,
                   "compiler_config_sha256":compiler_sha,"local_cases":count,
                   "duration_ms":round((time.monotonic()-started)*1000)})
    if failure:
        report["failure"]=failure
    (jobdir/"report.json").write_text(json.dumps(report,sort_keys=True))
    return status,report


def claim_daily_cycle(db, day, now):
    with db:
        return db.execute("INSERT OR IGNORE INTO outcome_cycles VALUES (?, ?)", (day, now)).rowcount == 1


def cycle(db,frontiers,execute,now=None,day=None,*,daily=False):
    now=int(time.time()) if now is None else now
    day=datetime.fromtimestamp(now,UTC).date().isoformat() if day is None else day
    if daily and any(eligible_frontier(row, target) for target, row in frontiers.items()):
        if not claim_daily_cycle(db, day, now):
            return {"state":"daily_complete_or_in_progress","executed":[],
                    "jobs":dict(db.execute("SELECT job,state FROM outcome_jobs")),"new_glp":None}
    completed=[]
    for _ in range(MAX_PER_RUN):
        next_job=choose(db,frontiers,now,day)
        if next_job is None:
            break
        name,target=next_job
        reserve(db,name,day,now)
        try:
            status,report=execute(name,target,frontiers[target])
            if status not in TERMINAL|{"infra_failed"}:
                raise ValueError("Invalid state")
        except (OSError,ValueError,KeyError,TypeError):
            status,report="infra_failed",{"state":"infra_failed","job":name,"target":target,
                                           "failure":"local_input_or_runtime"}
        with db:
            db.execute("UPDATE outcome_jobs SET state=?,report=? WHERE job=?",(status,json.dumps(report,sort_keys=True),name))
        completed.append({"job":name,"target":target,"state":status,**{k:report[k] for k in ("candidate_gas","frontier_cutoff","runtime_bytes") if k in report}})
    states=dict(db.execute("SELECT job,state FROM outcome_jobs"))
    if "proof_ready" in states.values():
        state="proof_ready_for_review"
    elif not db.execute("SELECT 1 FROM outcome_jobs WHERE state NOT IN ('proof_ready','screened_out','proof_timeout','proof_failed','local_failed','retired') AND attempts<2").fetchone():
        state="reviewed_hypotheses_exhausted"
    else:
        state="checkpointed"
    return {"state":state,"executed":completed,"jobs":states,"new_glp":None}


def apply_catalog(db,closed,active):
    with db:
        for target in closed:
            db.execute("UPDATE outcome_jobs SET state='retired' WHERE target=? AND state IN ('queued','infra_failed','running')",(target,))
        for target in active:
            db.execute("UPDATE outcome_jobs SET state='queued' WHERE target=? AND state='retired'",(target,))


def read_frontiers():
    from genlayer_py.chains import studionet
    from genlayer_py.client.genlayer_client import GenLayerClient
    from genlayer_py.types import TransactionHashVariant
    from types import SimpleNamespace
    from .research_frontier import LEDGER, RECORD
    if studionet.id!=61999 or studionet.rpc_urls["default"]["http"]!=["https://studio.genlayer.com/api"]:
        raise ValueError("Wrong Studio network")
    config="https://raw.githubusercontent.com/MuncleUscles/pq-ratchets/main/.open-math/"
    intake=get_json(config+"wallet-intake.json")
    protocol=get_json(config+"open.json")
    if (intake.get("clientCommit")!=PIN or protocol.get("protocol",{}).get("commit")!=PIN
            or intake.get("config",{}).get("ledger")!=LEDGER):
        raise ValueError("Official verifier pin or ledger changed; review required")
    catalog=get_json("https://pnp.fun/ethereum-pq/bounties.json")
    listed=catalog.get("ratchets",{}).get("targets")
    if not isinstance(listed,list):
        raise ValueError("Official ratchet listing unavailable")
    active={x.get("id") for x in listed if isinstance(x,dict) and x.get("checker")=="evm-equivalence-v1"
            and x.get("status") not in {"closed","retired","disabled","paused"}}
    closed={x.get("id") for x in listed if isinstance(x,dict) and x.get("status") in {"closed","retired","disabled","paused"}}
    client=GenLayerClient(studionet)
    result={}
    diagnostics={}
    for target in sorted(set(jobs.JOBS.values()) & active):
        try:
            row=client.read_contract(LEDGER,"get_ratchet",args=[target],account=SimpleNamespace(address=LEDGER),
                transaction_hash_variant=TransactionHashVariant.LATEST_FINAL)
            if (isinstance(row,dict) and row.get("id")==target and row.get("direction")=="minimize"
                and isinstance(row.get("best_record"),str) and RECORD.fullmatch(row["best_record"])
                and type(row.get("best_metric")) is int and type(row.get("min_step_delta")) is int
                and 0<row["min_step_delta"]<row["best_metric"]<1_000_000):
                result[target]={"scope":"latest-final","target":target,"best_gas":row["best_metric"],
                    "cutoff":row["best_metric"]-row["min_step_delta"],"observed_epoch":int(time.time()),
                    "accepted_record":row["best_record"]}
            else:
                diagnostics[target]="finalized_record_invalid"
        except (OSError,ValueError,TypeError,RuntimeError):
            diagnostics[target]="finalized_read_failed"
    for target in jobs.JOBS.values():
        if target not in active:
            diagnostics[target]="official_target_closed" if target in closed else "not_listed_for_checker"
    return result,closed,active,diagnostics


def hourly_cycle(db, args, frontiers):
    coordinator = Coordinator()
    def alive():
        try:
            return coordinator.request("research-check", hour=args.hour).get("state") == "leased"
        except CoordinationError:
            return False

    if not alive():
        return {"state":"admission_unavailable","executed":[],"jobs":{},"new_glp":None,
                "hourly":{"state":"blocked","reason":"lease_or_halt"}}
    supervisor.initialize(db)
    now = int(time.time())
    owner = os.environ["GITHUB_RUN_ID"]
    recovered = supervisor.recover(db, now)
    observations = supervisor.poll_due(db, owner, now) if alive() else []
    family = None
    if args.plan and args.plan.is_file():
        record = json.loads(args.plan.read_text())
        if isinstance(record, dict) and record.get("family") in supervisor.VERIFY["families"]:
            family = record["family"]
    frontier = frontiers.get(supervisor.v2_decoder.TARGET)
    supervisor.register_experiments(db, frontier, now, family)
    legacy = db.execute("SELECT job,target FROM outcome_jobs WHERE state='queued' AND attempts=0").fetchall()
    for name,target in legacy:
        if name in supervisor.v2_decoder.JOBS or jobs.JOBS.get(name) != target or not eligible_frontier(frontiers.get(target),target):
            continue
        source,compiler=candidate_config(name,target,args.baseline)
        supervisor.register_candidate(db,name,target,name,source,compiler,frontiers[target],now,priority=5)
    def check(name,target,current):
        status,report=run_job(args.output,name,target,current,args.baseline)
        with db:
            db.execute("UPDATE outcome_jobs SET state=?,report=?,checked_at=?,attempts=attempts+1 WHERE job=?",
                       (status,json.dumps(report,sort_keys=True),int(time.time()),name))
        return status,report
    def intent(source):
        try:
            return coordinator.request("research-intent", hour=args.hour, job=source).get("state")
        except CoordinationError:
            return None

    completed = supervisor.execute_ready(db,frontiers,owner,now,check,alive,
                                         deadline=args.lease_until - 15,reserve_intent=intent)
    planned = db.execute("SELECT count(*) FROM v2_jobs WHERE kind='experiment' AND state IN ('DISCOVERED','READY','LEASED','RUNNING','RETRY_AT')").fetchone()[0]
    next_poll = db.execute("SELECT min(next_poll_at) FROM v2_jobs WHERE state IN ('WAITING_EXTERNAL','RETRY_AT')").fetchone()[0]
    state = "checkpointed" if planned or completed else "reviewed_hypotheses_exhausted"
    hourly = {"state":"completed" if completed else "idle","recovered":recovered,"external_reads":observations,
              "next_poll_at":next_poll,"models_used_for_ordering":bool(family),
              "reason":None if completed else "no_fresh_frontier" if not frontiers else "halt_budget_or_exhausted"}
    jobs = {row[0]: "queued" if row[1] in {"DISCOVERED","READY","LEASED","RUNNING","RETRY_AT"} else row[1].lower()
            for row in db.execute("SELECT json_extract(spec,'$.tool'),state FROM v2_jobs WHERE kind='experiment'")}
    return {"state":state,"executed":completed,"jobs":jobs,"hourly":hourly,"new_glp":None}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--daily",action="store_true")
    p.add_argument("--hour",type=int)
    p.add_argument("--lease-until",type=int)
    p.add_argument("--plan",type=Path)
    args=p.parse_args()
    if args.hour is not None and (args.lease_until is None or args.daily):
        p.error("Hourly execution requires a shared lease and replaces the daily admission gate")
    args.output.mkdir(mode=0o755,parents=True,exist_ok=True)
    with sqlite3.connect(args.db) as db:
        initialize(db)
        try:
            frontiers,closed,active,diagnostics=read_frontiers()
            apply_catalog(db,closed,active)
        except (SourceError,ValueError,TypeError,KeyError,RuntimeError,OSError):
            frontiers,diagnostics={},{"catalog":"unavailable"}
        if args.hour is not None:
            result=hourly_cycle(db,args,frontiers)
        else:
            result=cycle(db,frontiers,lambda name,target,frontier:run_job(args.output,name,target,frontier,args.baseline),
                         daily=args.daily)
        ready_dir=args.output/"verified-candidates"
        ready_dir.mkdir(exist_ok=True)
        candidates={}
        for name,target,details in db.execute("SELECT job,target,report FROM outcome_jobs WHERE state='proof_ready'"):
            if name not in jobs.JOBS or not details:
                continue
            report=json.loads(details)
            qualification=ready_qualification(report,target,frontiers.get(target))
            candidates[name]=qualification
            if qualification=="review_ready":
                (ready_dir/(name+".json")).write_text(json.dumps(report,sort_keys=True))
        if args.hour is not None:
            for spec_json in db.execute("SELECT spec FROM v2_jobs WHERE state='VERIFIED'"):
                spec=json.loads(spec_json[0])
                name=spec["tool"]
                path=args.output/name/"verified-candidate.json"
                stored=db.execute("SELECT report FROM outcome_jobs WHERE job=?", (name,)).fetchone()
                if stored and stored[0]:
                    report=json.loads(stored[0])
                elif path.is_file() and (path.parent/"report.json").is_file():
                    report=json.loads((path.parent/"report.json").read_text())
                else:
                    candidates[name]="artifact_unavailable"
                    continue
                qualification=ready_qualification(report,spec["target"],frontiers.get(spec["target"]))
                candidates[name]=qualification
                if qualification=="review_ready":
                    (ready_dir/(name+".json")).write_text(json.dumps(report,sort_keys=True))
    result["candidate_qualification"]=candidates
    result["frontier_diagnostics"]=diagnostics
    result["frontiers"]=frontiers
    result["unavailable_targets"]=sorted(set(jobs.JOBS.values())-set(frontiers))
    if not frontiers:
        result["blocker"]="fresh official intake or frontier unavailable"
    (args.output/"decision.json").write_text(json.dumps(result,sort_keys=True))
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
