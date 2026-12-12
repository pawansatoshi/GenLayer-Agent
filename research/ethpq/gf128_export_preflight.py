"""Unsigned exact GF128 preflight artifact, with fresh finalized eligibility."""
import hashlib,json,sys,time
from pathlib import Path
from types import SimpleNamespace
TARGET="leanpcs-gf128-mulfield-coset8-evm"
EXPECTED="8c50b8d36f30bd7d0ad1abff5917545d3e5e689e983a61aed01e216d308c757a"
BASELINE="743ffbfb0589e4182625d4a95d8ec6323f52285b2fd8d414fd0d2a53244dc1a2"
ANCHOR="2721681181c33ead8a4f251b5c167d7055a16a0c"
def emit(**kw):print(json.dumps(kw,sort_keys=True),flush=True)
def prepare(path):
    from scripts.agent698.protocol_compatibility import resolve
    from scripts.agent698.sources import get_json
    from scripts.agent698.research_frontier import LEDGER,parse_ratchet
    from genlayer_py.chains import studionet
    from genlayer_py.client.genlayer_client import GenLayerClient
    from genlayer_py.types import TransactionHashVariant
    compatibility=resolve()
    assert compatibility["executed_checker"]==ANCHOR and compatibility["claim_authorized"] is False
    assert studionet.id==61999 and studionet.rpc_urls["default"]["http"]==["https://studio.genlayer.com/api"]
    cat=get_json("https://pnp.fun/ethereum-pq/bounties.json")
    assert any(t.get("id")==TARGET and t.get("checker")=="evm-equivalence-v1" and t.get("status") not in {"closed","retired","disabled","paused"} for t in cat["ratchets"]["targets"] if isinstance(t,dict))
    row=GenLayerClient(studionet).read_contract(LEDGER,"get_ratchet",args=[TARGET],account=SimpleNamespace(address=LEDGER),transaction_hash_variant=TransactionHashVariant.LATEST_FINAL)
    f=parse_ratchet(row);f.update(protocol_compatibility=compatibility,observed_epoch=int(time.time()))
    emit(stage="frontier",**f)
    if not 0<9687<=f["cutoff"]:raise ValueError("GF128 historical candidate superseded")
    path.write_text(json.dumps(f,sort_keys=True))
def export(root,out):
    from ratchet import evm_miter as V,evm_gas
    from coset_composed_equivalence import rebuild
    raw=(root/"baseline.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest()==BASELINE
    artifact=json.loads(raw)
    assert artifact["target"]==TARGET
    f=json.loads((root/"frontier.json").read_text())
    assert f["target"]==TARGET and f["protocol_compatibility"]["executed_checker"]==ANCHOR
    assert 0<=time.time()-f["observed_epoch"]<=900
    prefix,old=artifact["source"].split("function pcl(a, B) -> acc {",1)
    _,suffix=old.split("}",1)
    source=prefix+(root/"sparse.yul").read_text()+suffix
    start=source.index("function clmulScalar(a, B) -> z {")
    opening=source.index("{",start);depth=1;end=opening+1
    while depth:
        depth+=(source[end]=="{")-(source[end]=="}");end+=1
    source=source[:start]+"function clmulScalar(a, B) -> z { z := pcl(a, shl(64,B)) }"+source[end:]
    code,cfg=rebuild()
    assert V.compile_source(source,artifact["compiler"])==code
    assert len(code)==959 and hashlib.sha256(code).hexdigest()==EXPECTED
    assert len(code)<=cfg["target"]["max_codesize"]
    with evm_gas.Anvil(evm_gas.binary_path()) as a:
        V.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],a,V.target_limits(cfg["target"]))
        ref,gas=V.measure_gas(cfg,code,a)
    assert gas==9687 and gas<=f["cutoff"]
    result={"format":"evm-equivalence-v1","target":TARGET,"source":source,"compiler":artifact["compiler"],"bytecode":"0x"+code.hex()}
    data=json.dumps(result,indent=2)+"\n"
    (out/"candidate.json").write_text(data)
    emit(stage="export",measured_gas=gas,reference_gas=ref,cutoff=f["cutoff"],runtime_bytes=len(code),runtime_sha256=EXPECTED,artifact_sha256=hashlib.sha256(data.encode()).hexdigest(),corpus_cases=len(cfg["valid"])+len(cfg["behavior"]),official_equivalence=False,submission_ready=False)
    emit(stage="artifact",artifact=result)
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="export":export(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise SystemExit("unsupported mode")
