"""Prepare exact Falcon preflight artifact, never sign or register a claim."""
import hashlib,json,sys,time
from pathlib import Path
from types import SimpleNamespace
PIN="f13f1c82d24ef4ceb6341560ac9beb3039ae5742"
TARGET="ethfalcon-normalize512-evm"
HASH="847d3ffd86ed75d97e296ae9e07f98e3f611011be45c1f78236214d215c6c51b"
REF_HASH="ee5bf43e8be8b0cb35d748a9b9d5fe4d48fdf477afb30b81e9d52209a3d945ef"
POLICY="8f4edd4e8703549f8a25c23c5c75227e9e5bfccd456765f7288f408e7987a078"
def emit(**kw):print(json.dumps(kw,sort_keys=True),flush=True)
def prepare(path):
    from scripts.agent698.sources import get_json
    from scripts.agent698.research_frontier import LEDGER,RECORD
    from genlayer_py.chains import studionet
    from genlayer_py.client.genlayer_client import GenLayerClient
    from genlayer_py.types import TransactionHashVariant
    from research.ethpq.falcon_sparse_square_screen import candidate
    root="https://raw.githubusercontent.com/MuncleUscles/pq-ratchets/main/.open-math/"
    policy=get_json(root+"open.json");intake=get_json(root+"wallet-intake.json")
    emit(stage="protocol_check",expected=PIN,configured=policy["protocol"]["commit"],intake=intake["clientCommit"])
    assert policy["protocol"]["commit"]==intake["clientCommit"]==PIN
    assert policy["policy"]["sha256"]==intake["config"]["policy"]==POLICY
    assert intake["config"]["ledger"]==LEDGER and intake["chainId"]==studionet.id==61999
    assert studionet.rpc_urls["default"]["http"]==["https://studio.genlayer.com/api"]
    catalog=get_json("https://pnp.fun/ethereum-pq/bounties.json")
    active={t["id"] for t in catalog["ratchets"]["targets"] if isinstance(t,dict) and t.get("checker")=="evm-equivalence-v1" and t.get("status") not in {"closed","retired","disabled","paused"}}
    assert TARGET in active
    r=GenLayerClient(studionet).read_contract(LEDGER,"get_ratchet",args=[TARGET],account=SimpleNamespace(address=LEDGER),transaction_hash_variant=TransactionHashVariant.LATEST_FINAL)
    assert r["id"]==TARGET and r["direction"]=="minimize" and RECORD.fullmatch(r["best_record"])
    best,step=r["best_metric"],r["min_step_delta"]
    assert type(best) is int and type(step) is int and 0<step<best<1000000
    cutoff=best-step
    f={"scope":"latest-final","target":TARGET,"best_gas":best,"cutoff":cutoff,"record":r["best_record"],"observed_epoch":int(time.time()),"protocol_pin":PIN}
    emit(stage="frontier",**f)
    if not 4000<=47650<=cutoff:raise ValueError("Historical candidate no longer fits finalized rung")
    source=candidate("triple_shift")
    compiler={"language":"Yul","optimize":False,"optimize_runs":200,"via_ir":False}
    path.write_text(json.dumps({"frontier":f,"source":source,"compiler":compiler},sort_keys=True))
def export(reqpath,out):
    from ratchet import evm_miter as V,evm_gas
    req=json.loads(reqpath.read_text());f=req["frontier"]
    assert f["target"]==TARGET and f["protocol_pin"]==PIN
    cfg=V.load_target(TARGET);assert hashlib.sha256(cfg["reference"]).hexdigest()==REF_HASH
    code=V.compile_source(req["source"],req["compiler"])
    assert len(code)==807 and hashlib.sha256(code).hexdigest()==HASH
    assert len(code)<=cfg["target"]["max_codesize"]
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        V.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],anvil,V.target_limits(cfg["target"]))
        ref,gas=V.measure_gas(cfg,code,anvil)
    assert 4000<=gas<=f["cutoff"] and gas==47650
    art={"format":"evm-equivalence-v1","target":TARGET,"source":req["source"],"compiler":req["compiler"],"bytecode":"0x"+code.hex()}
    raw=json.dumps(art,indent=2)+"\n"
    (out/"candidate.json").write_text(raw)
    emit(stage="export",artifact_sha256=hashlib.sha256(raw.encode()).hexdigest(),runtime_sha256=HASH,runtime_bytes=len(code),measured_gas=gas,reference_gas=ref,corpus_cases=len(cfg["valid"])+len(cfg["behavior"]),official_equivalence=False,submission_ready=False)
    # Public research artifact, no wallet or private material; recoverable from immutable logs.
    emit(stage="artifact",artifact=art)
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="export":export(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise SystemExit("unsupported mode")
