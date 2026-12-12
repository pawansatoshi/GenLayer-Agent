"""Persistent, bounded research decisions. No credential use or external writes."""
import argparse
import hashlib
import json
import sqlite3
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from research.ethpq import outcome_jobs as jobs
from .sources import get_json, SourceError

# The wallet-intake client and mathematical checker have separate revisions.
# Upstream comparison: no ratchet files changed between these commits.
PIN = "d650601451e51ac9cd04687b176544531d5d32d5"
# Read-only intake pin reviewed against upstream open.json and wallet-intake.json.
# 217b7833..27216811 contains no ratchet changes; policy and ledger unchanged.
CLIENT_PIN = "2721681181c33ead8a4f251b5c167d7055a16a0c"
INTAKE_POLICY = "8f4edd4e8703549f8a25c23c5c75227e9e5bfccd456765f7288f408e7987a078"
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
    ready={row[0] for row in db.execute("SELECT target FROM outcome_jobs WHERE state='proof_ready'")}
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
    if outcome=="proof_ready" and report.get("checker_revision")==PIN:
        verdict=report.get("verdict",{})
        artifact=report.get("artifact")
        if not isinstance(artifact,dict) or artifact.get("target")!=target or not isinstance(artifact.get("source"),str) or hashlib.sha256(artifact["source"].encode()).hexdigest()!=source_sha:
            return "infra_failed"
        try:
            digest=hashlib.sha256(bytes.fromhex(artifact["bytecode"].removeprefix("0x"))).hexdigest()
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


def run_job(root,name,target,frontier,baseline,proof_seconds=90):
    if proof_seconds not in (90,1200,1500):
        raise ValueError("Unsupported proof budget")
    jobdir=root/name
    jobdir.mkdir(mode=0o755,exist_ok=True)
    count=jobs.candidate_selfcheck(name)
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
    source_sha=hashlib.sha256(source.encode()).hexdigest()
    request={"target":target,"source":source,"compiler":compiler,"frontier":frontier,"source_sha256":source_sha,"proof_seconds":proof_seconds}
    if name == jobs.PACKED8_FULL:
        request["expected_bytecode_sha256"] = jobs.PACKED8_BYTECODE_SHA
    (jobdir/"request.json").write_text(json.dumps(request))
    (jobdir/"request.json").chmod(0o644)
    container="agent698-outcome-"+name
    command=["docker","run","--rm","--name",container,"--network","none","--read-only",
        "--cap-drop","ALL","--security-opt","no-new-privileges","--user","65534:65534",
        "--memory","12g" if proof_seconds==1500 else ("6g" if proof_seconds>=1200 else "2g"),"--memory-swap","12g" if proof_seconds==1500 else ("6g" if proof_seconds>=1200 else "2g"),"--cpus","2","--pids-limit","128" if proof_seconds>=1200 else "64","--tmpfs","/tmp:rw,nosuid,nodev,size=64m,mode=1777",
        "--env","PYTHONPATH=/trusted","--volume",str(Path(".proof-tools/ratchet").resolve())+":/trusted/ratchet:ro",
        "--volume",str(Path("research/ethpq/outcome_check.py").resolve())+":/check.py:ro",
        "--volume",str(jobdir.resolve())+":/input:ro",IMAGE,"python3","-B","/check.py"]
    try:
        result=subprocess.run(command,check=False,capture_output=True,text=True,timeout=proof_seconds+120)
        report=json.loads(result.stdout) if result.returncode==0 else {}
    except (subprocess.TimeoutExpired,ValueError,OSError):
        report={}
    finally:
        try:
            subprocess.run(["docker","rm","-f",container],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=False)
        except (OSError,subprocess.TimeoutExpired):
            pass
    status=classify(report,target,frontier,source_sha)
    if status=="proof_ready":
        (jobdir/"verified-candidate.json").write_text(json.dumps(report["artifact"],sort_keys=True))
    report.update({"state":status,"job":name,"target":target,"source_sha256":source_sha,"local_cases":count})
    (jobdir/"report.json").write_text(json.dumps(report,sort_keys=True))
    return status,report


def cycle(db,frontiers,execute,now=None,day=None):
    now=int(time.time()) if now is None else now
    day=datetime.fromtimestamp(now,UTC).date().isoformat() if day is None else day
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
            status,report="infra_failed",{"state":"infra_failed","job":name,"target":target}
        with db:
            db.execute("UPDATE outcome_jobs SET state=?,report=? WHERE job=?",(status,json.dumps(report,sort_keys=True),name))
        completed.append({"job":name,"target":target,"state":status,**{k:report[k] for k in ("candidate_gas","frontier_cutoff","runtime_bytes","stage","error_type","checker_error","checker_exit_code","memory_events_after") if k in report}})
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


def validate_intake(intake, ledger):
    """Fail closed on unreviewed client, policy, network or ledger changes."""
    config = intake.get("config", {}) if isinstance(intake, dict) else {}
    if (not isinstance(intake, dict) or not isinstance(config, dict)
            or intake.get("clientCommit") != CLIENT_PIN
            or intake.get("chainId") != 61999
            or config.get("ledger") != ledger
            or config.get("repository") != "MuncleUscles/pq-ratchets"
            or config.get("problem") != "pq-ratchets"
            or config.get("version") != "wallet-intake-v1"
            or config.get("policy") != INTAKE_POLICY):
        raise ValueError("Official intake client, policy or ledger changed; review required")


def read_frontiers():
    from genlayer_py.chains import studionet
    from genlayer_py.client.genlayer_client import GenLayerClient
    from genlayer_py.types import TransactionHashVariant
    from types import SimpleNamespace
    from .research_frontier import LEDGER, RECORD
    if studionet.id!=61999 or studionet.rpc_urls["default"]["http"]!=["https://studio.genlayer.com/api"]:
        raise ValueError("Wrong Studio network")
    from .protocol_compatibility import resolve, fingerprint
    compatibility=resolve(get_json)
    if compatibility["image"]!=IMAGE or fingerprint(get_json,PIN)!=compatibility["checker_fingerprint"]:
        raise ValueError("Historical runner checker differs from compatible reviewed anchor")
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
                    "cutoff":row["best_metric"]-row["min_step_delta"],"observed_epoch":int(time.time())}
            else:
                diagnostics[target]="finalized_record_invalid"
        except (OSError,ValueError,TypeError,RuntimeError):
            diagnostics[target]="finalized_read_failed"
    for target in jobs.JOBS.values():
        if target not in active:
            diagnostics[target]="official_target_closed" if target in closed else "not_listed_for_checker"
    return result,closed,active,diagnostics


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--baseline",type=Path,required=True)
    args=p.parse_args()
    args.output.mkdir(mode=0o755,parents=True,exist_ok=True)
    with sqlite3.connect(args.db) as db:
        initialize(db)
        try:
            frontiers,closed,active,diagnostics=read_frontiers()
            apply_catalog(db,closed,active)
        except (SourceError,ValueError,TypeError,KeyError,RuntimeError,OSError):
            frontiers,diagnostics={},{"catalog":"unavailable"}
        result=cycle(db,frontiers,lambda name,target,frontier:run_job(args.output,name,target,frontier,args.baseline))
        ready_dir=args.output/"verified-candidates"
        ready_dir.mkdir(exist_ok=True)
        for name,details in db.execute("SELECT job,report FROM outcome_jobs WHERE state='proof_ready'"):
            if name in jobs.JOBS and details:
                report=json.loads(details)
                if isinstance(report.get("artifact"),dict):
                    (ready_dir/(name+".json")).write_text(json.dumps(report,sort_keys=True))
    result["frontier_diagnostics"]=diagnostics
    result["frontiers"]=frontiers
    result["unavailable_targets"]=sorted(set(jobs.JOBS.values())-set(frontiers))
    if not frontiers:
        result["blocker"]="fresh official intake or frontier unavailable"
    (args.output/"decision.json").write_text(json.dumps(result,sort_keys=True))
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
