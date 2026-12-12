"""Read-only WHIR research screen; exact official checker, no submission."""
import hashlib,json,random,subprocess,sys,time
from pathlib import Path
TARGET="whir-johnson128-coset8-evm"
PIN="2721681181c33ead8a4f251b5c167d7055a16a0c"
POLICY="8f4edd4e8703549f8a25c23c5c75227e9e5bfccd456765f7288f408e7987a078"
P=2130706433
MASK=(1<<64)-1
BIAS=16*P*P
def emit(**kw):print(json.dumps(kw,sort_keys=True),flush=True)

def frontier():
    from scripts.agent698.outcome_worker import get_json
    from scripts.agent698.research_frontier import LEDGER,RECORD
    from genlayer_py.chains import studionet
    from genlayer_py.client.genlayer_client import GenLayerClient
    from genlayer_py.types import TransactionHashVariant
    from types import SimpleNamespace
    base="https://raw.githubusercontent.com/MuncleUscles/pq-ratchets/main/.open-math/"
    intake,protocol=get_json(base+"wallet-intake.json"),get_json(base+"open.json")
    assert intake["chainId"]==studionet.id==61999
    assert studionet.rpc_urls["default"]["http"]==["https://studio.genlayer.com/api"]
    assert intake["clientCommit"]==protocol["protocol"]["commit"]==PIN
    assert intake["config"]["ledger"]==LEDGER and intake["config"]["policy"]==protocol["policy"]["sha256"]==POLICY
    assert intake["config"]["repository"]=="MuncleUscles/pq-ratchets" and intake["config"]["problem"]=="pq-ratchets"
    cat=get_json("https://pnp.fun/ethereum-pq/bounties.json")
    row=next(x for x in cat["ratchets"]["targets"] if x["id"]==TARGET)
    assert row["checker"]=="evm-equivalence-v1" and row.get("status") not in {"closed","retired","disabled","paused"}
    r=GenLayerClient(studionet).read_contract(LEDGER,"get_ratchet",args=[TARGET],account=SimpleNamespace(address=LEDGER),
        transaction_hash_variant=TransactionHashVariant.LATEST_FINAL)
    assert r["id"]==TARGET and r["direction"]=="minimize" and RECORD.fullmatch(r["best_record"])
    b,d=r["best_metric"],r["min_step_delta"]
    assert type(b)==type(d)==int and d==630 and 0<d<b<1_000_000
    return dict(scope="latest-final",target=TARGET,best_gas=b,cutoff=b-d,record=r["best_record"],observed_epoch=int(time.time()),eligible=b-d>=1500)

def source(mode):
    # Single-word elements; calldata validation and all five Keccak absorptions
    # are identical to the public reference. No external state.
    lines=["// SPDX-License-Identifier: MIT",
    "// Independent WHIR Johnson-128 arithmetic research; reference: pq-ratchets public baseline.",
    'object "WhirPackedResearch" { code {',
    '  if or(callvalue(),or(lt(calldatasize(),356),xor(shr(224,calldataload(0)),0xdebe7441))) { revert(0,0) }',
    '  let claim := calldataload(324)',
    '  if bad(claim) { revert(0,0) }',
    '  let sum := 0',
    '  for { let i := 0 } lt(i,8) { i := add(i,1) } {',
    '    let w := calldataload(add(68,shl(5,i)))',
    '    if bad(w) { revert(0,0) }',
    '    mstore(add(128,shl(5,i)),w)',
    '    sum := plus(sum,w)',
    '  }',
    '  let ok := eq(sum,claim)',
    '  mstore(0,calldataload(4)) mstore(32,calldataload(36))',
    '  let state := keccak256(0,64)',
    '  let width := 8',
    '  for { let r := 0 } lt(r,3) { r := add(r,1) } {',
    '    mstore(0,state) mstore(32,r) state := keccak256(0,64)',
    '    let alpha := 0']
    for k in range(5):lines.append(f'    alpha := or(alpha,shl({32*k},mod(and(shr({48*k},state),0xffffffffffff),{P})))')
    lines+=['    width := shr(1,width)',
    '    for { let j := 0 } lt(j,width) { j := add(j,1) } {',
    '      let addr := add(128,shl(6,j)) let a := mload(addr) let b := mload(add(addr,32))',
    '      mstore(add(128,shl(5,j)),plus(a,product(alpha,minus(b,a))))',
    '    }','  }',
    '  let folded := mload(128)',
    '  mstore(0,state) mstore(32,folded) mstore(0,keccak256(0,64)) mstore(64,ok) return(0,96)',
    f'  function lane(w,k) -> x {{ x := and(shr(shl(5,k),w),0xffffffff) }}',
    '  function bad(w) -> x { x := shr(160,w)']
    for k in range(5):lines.append(f'    x := or(x,iszero(lt(lane(w,{k}),{P})))')
    lines+=['  }','  function plus(a,b) -> x {']
    for k in range(5):lines.append(f'    x := or(x,shl({32*k},addmod(lane(a,{k}),lane(b,{k}),{P})))')
    lines+=['  }','  function minus(a,b) -> x {']
    for k in range(5):lines.append(f'    x := or(x,shl({32*k},addmod(lane(a,{k}),sub({P},lane(b,{k})),{P})))')
    lines+=['  }','  function product(a,b) -> out {']
    # Memory t[0:9] is scratch outside live fold array and transcript.
    if mode=="packed":
        for v in ("a","b"):
            lines.append(f'    let {v}l := or(lane({v},0),or(shl(64,lane({v},1)),shl(128,lane({v},2))))')
            lines.append(f'    let {v}h := or(lane({v},3),shl(64,lane({v},4)))')
        lines+=['    let ll := mul(al,bl) let hh := mul(ah,bh) let lh := mul(al,bh) let hl := mul(ah,bl)']
        terms=[[] for _ in range(9)]
        for i in range(4):terms[i].append(f'and(shr({64*i},ll),{MASK})')
        terms[4].append('mul(lane(a,2),lane(b,2))')
        for i in range(3):terms[6+i].append(f'and(shr({64*i},hh),{MASK})')
        for i in range(4):
            for v in ("lh","hl"):terms[3+i].append(f'and(shr({64*i},{v}),{MASK})')
    else:
        terms=[[f'mul(lane(a,{i}),lane(b,{j}))' for i in range(5) for j in range(5) if i+j==k] for k in range(9)]
    def add(xs):
        if not xs:return "0"
        out=xs[0]
        for x in xs[1:]:out=f"add({out},{x})"
        return out
    for k,t in enumerate(terms):lines.append(f'    mstore({512+32*k},{add(t)})')
    # Exact linear reduction of the nine convolution coefficients.
    posneg=[((0,5),(8,)),((1,6),()),((2,7,8),(5,)),((3,8),(6,)),((4,),(7,))]
    for k,(pos,neg) in enumerate(posneg):
        aa=add([str(BIAS)]+[f'mload({512+32*j})' for j in pos])
        bb=add([f'mload({512+32*j})' for j in neg])
        lines.append(f'    out := or(out,shl({32*k},mod(sub({aa},{bb}),{P})))')
    return "\n".join(lines+['  }','} }'])+"\n"

def math_check():
    assert 3*(P-1)**2<1<<64
    assert BIAS>5*(P-1)**2 and BIAS+15*(P-1)**2<1<<256 and BIAS%P==0
    rng=random.Random(698)
    for i in range(4096):
        t=[rng.randrange(5*(P-1)**2+1) for _ in range(9)]
        a=t[:]
        for k in range(8,4,-1):a[k-5]+=a[k];a[k-3]-=a[k]
        b=[t[0]+t[5]-t[8],t[1]+t[6],t[2]+t[7]+t[8]-t[5],t[3]+t[8]-t[6],t[4]-t[7]]
        assert a[:5]==b
    emit(stage="math",reduction_checks=4096,carry_bound=3*(P-1)**2,field_zero_bias=BIAS)

def prepare(out):
    math_check()
    f=frontier();emit(stage="frontier",**f)
    variants=[]
    for mode in ("packed","scalar"):
        for opt in (False,True):
            src=source(mode)
            variants.append(dict(name=mode+("_opt" if opt else "_raw"),source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),
                compiler=dict(language="Yul",optimize=opt,optimize_runs=200,via_ir=False)))
    out.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))

def proof(artifact,label,output):
    file=output/(label+".json");file.write_text(json.dumps(artifact))
    t=time.monotonic()
    try:
        p=subprocess.run([sys.executable,"-B","-m","ratchet.run","evm-equivalence-v1",str(file)],capture_output=True,text=True,timeout=180)
        (output/(label+"-proof.log")).write_text(p.stdout+"\n"+p.stderr)
        emit(stage="stock_proof",variant=label,exit_code=p.returncode,seconds=round(time.monotonic()-t,3),stdout=p.stdout[-12000:],stderr=p.stderr[-1000:],official_acceptance=False)
        return p.returncode==0
    except subprocess.TimeoutExpired:
        emit(stage="proof_timeout",variant=label,official_acceptance=False)
        return False

def screen(request,control,output):
    from ratchet import evm_miter as V,evm_gas
    req=json.loads(request.read_text());a=json.loads(control.read_text())
    assert a["target"]==TARGET and a["format"]=="evm-equivalence-v1"
    cfg=V.load_target(TARGET);limits=V.target_limits(cfg["target"])
    cap=cfg["target"]["max_codesize"];assert cap==2048
    code=V.compile_source(a["source"],a["compiler"]);assert code==bytes.fromhex(a["bytecode"].removeprefix("0x"))
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        V.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],anvil,limits)
        ref,gas=V.measure_gas(cfg,code,anvil)
    emit(stage="control",gas=gas,reference_gas=ref,runtime_bytes=len(code),sha256=hashlib.sha256(code).hexdigest(),corpus_cases=len(cfg["valid"])+len(cfg["behavior"]))
    assert gas==3811
    if not proof(a,"control",output):raise RuntimeError("Pinned stock control did not pass; investigate before candidates")
    best=None
    # Deterministic extra valid/invalid calldata tests. Official corpus remains unchanged.
    rng=random.Random(698)
    def word(x):return x.to_bytes(32,"big")
    def packed():return sum(rng.randrange(P)<<(32*k) for k in range(5))
    extra=[]
    for i in range(32):
        w=[packed() for _ in range(8)]
        claim=sum((sum((v>>(32*k))&0xffffffff for v in w)%P)<<(32*k) for k in range(5))
        if i%2:claim=(claim&~0xffffffff)|(((claim&0xffffffff)+1)%P)
        cd=bytes.fromhex("debe7441")+word(rng.getrandbits(256))+word(rng.getrandbits(256))+b"".join(map(word,w+[claim]))
        extra.append(cd)
    for k in range(9):
        for bad in (P,1<<160):
            w=[0]*9;w[k]=bad
            extra.append(bytes.fromhex("debe7441")+bytes(64)+b"".join(map(word,w)))
    for v in req["variants"]:
        name=v["name"]
        assert hashlib.sha256(v["source"].encode()).hexdigest()==v["source_sha256"]
        try:
            code=V.compile_source(v["source"],v["compiler"])
            if len(code)>cap:
                emit(stage="screen_rejected",variant=name,runtime_bytes=len(code),reason="code cap");continue
            with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
                V.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"]+extra,anvil,limits)
                ref,gas=V.measure_gas(cfg,code,anvil)
            qualifies=req["frontier"]["eligible"] and 1500<=gas<=req["frontier"]["cutoff"]
            art=dict(format="evm-equivalence-v1",target=TARGET,source=v["source"],compiler=v["compiler"],bytecode="0x"+code.hex())
            (output/(name+".json")).write_text(json.dumps(art))
            emit(stage="screen",variant=name,gas=gas,runtime_bytes=len(code),sha256=hashlib.sha256(code).hexdigest(),corpus_cases=len(cfg["valid"])+len(cfg["behavior"]),extra_cases=len(extra),qualifies=qualifies)
            if qualifies and (best is None or gas<best[0]):best=(gas,name,art)
        except Exception as exc:
            emit(stage="screen_rejected",variant=name,reason=str(exc)[:1000],error_type=type(exc).__name__)
    result=proof(best[2],best[1],output) if best else False
    emit(stage="final",qualifying_candidate=bool(best),stock_local_proof_passed=result,official_acceptance=False,portal_credit_verified=False)

if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="screen":screen(*map(Path,sys.argv[2:]))
    else:raise SystemExit("unknown mode")
