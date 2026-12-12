"""Mission 10 read-only prioritization: historical measured candidates vs fresh finalized ratchets.
Never equate measured gas or an independent certificate with stock acceptance.
"""
import json,time
from types import SimpleNamespace
from scripts.agent698.sources import get_json
from scripts.agent698.research_frontier import LEDGER,RECORD
from scripts.agent698.outcome_worker import PIN
from genlayer_py.chains import studionet
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import TransactionHashVariant
EVIDENCE=[
("ethfalcon-normalize512-evm",47650,807,"independent_candidate_model_pass; compiled_reference_link_missing; stock_exit_minus9","https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48942692683/job/150531189895"),
("leanpcs-gf128-mulfield-coset8-evm",9687,959,"independent_whole_program_pass; stock_timeout","https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48850141003/job/150213052960"),
("mldsa-unpackz256-packed-evm",23154,9043,"measured_only; insufficient_historical_gas_margin","https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48937497914"),
("whir-johnson128-coset8-evm",7995,1825,"measured_only; insufficient_historical_gas_margin","https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48951584727/job/150559857024")]
def emit(**kw):print(json.dumps(kw,sort_keys=True),flush=True)
def main():
    root="https://raw.githubusercontent.com/MuncleUscles/pq-ratchets/main/.open-math/"
    intake=get_json(root+"wallet-intake.json");policy=get_json(root+"open.json")
    if intake.get("clientCommit")!=PIN or policy.get("protocol",{}).get("commit")!=PIN or intake.get("config",{}).get("ledger")!=LEDGER:
        raise ValueError("Official configuration changed: review required")
    if studionet.id!=61999 or studionet.rpc_urls["default"]["http"]!=["https://studio.genlayer.com/api"]:
        raise ValueError("Unexpected network")
    catalog=get_json("https://pnp.fun/ethereum-pq/bounties.json")
    targets=catalog["ratchets"]["targets"]
    live={t["id"]:t for t in targets if isinstance(t,dict) and t.get("checker")=="evm-equivalence-v1" and t.get("status") not in {"closed","retired","disabled","paused"}}
    emit(stage="catalog",active_targets=sorted(live),protocol_pin=PIN)
    c=GenLayerClient(studionet)
    report=[]
    for target,gas,size,proof,url in EVIDENCE:
        if target not in live:
            emit(stage="portfolio",target=target,status="not_active",submission_ready=False)
            continue
        try:
            r=c.read_contract(LEDGER,"get_ratchet",args=[target],account=SimpleNamespace(address=LEDGER),transaction_hash_variant=TransactionHashVariant.LATEST_FINAL)
            if not isinstance(r,dict) or r.get("id")!=target or r.get("direction")!="minimize" or not isinstance(r.get("best_record"),str) or not RECORD.fullmatch(r["best_record"]):
                raise ValueError("Invalid finalized record")
            best,step=r["best_metric"],r["min_step_delta"]
            if type(best) is not int or type(step) is not int or not 0<step<best<1_000_000:
                raise ValueError("Invalid finalized metric")
            cutoff=best-step
            row=dict(target=target,scope="latest-final",observed_epoch=int(time.time()),best_gas=best,cutoff=cutoff,record=r["best_record"],historical_candidate_gas=gas,bytes=size,gas_headroom=cutoff-gas,historical_proof_state=proof,evidence=url,submission_ready=False)
            row["priority"]="proof_integration" if gas<=cutoff else "new_arithmetic_required"
            report.append(row);emit(stage="portfolio",**row)
        except Exception as e:
            emit(stage="portfolio",target=target,status="finalized_read_failed",reason=str(e)[:200],submission_ready=False)
    order=sorted(report,key=lambda r:(r["gas_headroom"]<0,-r["gas_headroom"]/r["cutoff"]))
    emit(stage="final",priorities=[r["target"] for r in order],ready=0,verified_new_credit=0,read_only=True)
if __name__=="__main__":main()
