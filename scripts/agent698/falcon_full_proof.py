"""One-shot full-budget verifier research, with no signing or external writes."""
import argparse,json
from pathlib import Path
from scripts.agent698.outcome_worker import read_frontiers,eligible_frontier,run_job
from research.ethpq.outcome_jobs import FALCON,FALCON_LONG

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--candidate",choices=sorted(FALCON_LONG),required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    live,closed,active,diagnostics=read_frontiers()
    if FALCON not in active or not eligible_frontier(live.get(FALCON),FALCON):
        raise SystemExit("No fresh finalized eligible Falcon frontier")
    state,report=run_job(args.output,args.candidate,FALCON,live[FALCON],Path("/unused"),proof_seconds=1500)
    result={k:v for k,v in report.items() if k!="artifact"}
    print(json.dumps(result,sort_keys=True))
    if state!="proof_ready":
        raise SystemExit("No official proof yet: "+state)
    # Retain the artifact and exact complete verdict; it is not an upstream submission.
    (args.output/"ready.json").write_text(json.dumps(report,sort_keys=True))

if __name__=="__main__":
    main()
