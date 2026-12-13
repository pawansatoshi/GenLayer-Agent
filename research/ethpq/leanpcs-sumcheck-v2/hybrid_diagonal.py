"""Research-only hybrid diagonal residue schedules (MIT).
Upstream leanEthereum/leanPCS@38432076; prior work Agent 698 paired residue.
No checker modifications, signatures, submission, or acceptance claims.
"""
import hashlib
import json
import random
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paired_residue import M,M128,W,R,P,PAR,TARGET,DESCRIPTOR,RAW_HASH,cl,oracle,prep,pair,red,emit,schedule_source

def diag(a,b):
    u=[(a>>i)&(R^1) for i in range(4)]
    v=[(b>>i)&P for i in range(4)]
    result=0
    for k in range(7):
        p=0
        for i in range(4):
            j=k-i
            if 0<=j<4:
                p ^= u[i]*v[j]
        result ^= (p&PAR)<<k
    for i in range(4):
        result ^= (b<<i)&-((a>>i)&1)
    return result&W

def check():
    # Each digit receives at most 15 terms, and the two 128-bit
    # convolution lanes are disjoint. XOR before parity projection
    # is exact because projection is linear over GF(2).
    assert (R^1).bit_count()==15
    n=0
    for i in range(64):
        for j in range(128):
            b=1<<(j if j<64 else j+64)
            assert diag(1<<i,b)==cl(1<<i,b)
            n+=1
    rng=random.Random(698)
    for _ in range(4096):
        a=rng.getrandbits(64)
        b=rng.getrandbits(64)|(rng.getrandbits(64)<<128)
        assert diag(a,b)==cl(a,b)
        n+=1
    for a in (0,1,M):
        for b in (0,1,M,M<<128,M|(M<<128)):
            assert diag(a,b)==cl(a,b)
            n+=1
    emit(stage="hybrid_model",cases=n,coefficient_bound=15)

def xor_expr(terms):
    if len(terms)==1:
        return terms[0]
    mid=len(terms)//2
    return f"xor({xor_expr(terms[:mid])},{xor_expr(terms[mid:])})"

def make_source(mode,correction):
    src=schedule_source(False,"inline-guard-parallel")
    # Retain exact ABI/transcript/reduction. Replace only the paired
    # carryless convolution function with generated diagonal schedules.
    begin=src.index("  function pcl(")
    end=src.index("  function reduce(",begin)
    lines=["  function pcl(a, v0, v1, v2, v3) -> out {"]
    if correction=="boolean":
        lines.append("   let b := or(or(v0,shl(1,v1)),or(shl(2,v2),shl(3,v3)))")
        for i in range(4):
            lines.append(f"   out := xor(out,and(shl({i},b),sub(0,and(shr({i},a),1))))")
    else:
        lines.append("   let low := and(a,15)")
        terms=[f"mul(low,shl({i},v{i}))" for i in range(4)]
        lines.append("   out := "+xor_expr(terms))
    for i in range(4):
        lines.append(f"   let u{i} := and(shr({i},a),{R^1:#x})")
    if mode=="direct":
        for k in range(7):
            terms=[f"mul(u{i},v{k-i})" for i in range(4) if 0<=k-i<4]
            lines.append(f"   out := xor(out,shl({k},and({xor_expr(terms)},{PAR:#x})))")
    else:
        # Two residue pairs use inner Karatsuba, with either outer
        # Karatsuba or explicit outer schoolbook (four pair products).
        groups=[("x","u0","u1","v0","v1",0),("y","u2","u3","v2","v3",4)]
        if mode=="inner":
            groups += [("z","u0","u1","v2","v3",2),("w","u2","u3","v0","v1",2)]
        else:
            groups += [("z","xor(u0,u2)","xor(u1,u3)","xor(v0,v2)","xor(v1,v3)",2)]
        for name,a,b,c,d,shift in groups:
            if mode=="inner":
                lines.append("   {")
            else:
                lines.extend([f"   let {name}","   {"])
            lines += [f"    let p := and(mul({a},{c}),{PAR:#x})",
                      f"    let q := and(mul({b},{d}),{PAR:#x})",
                      f"    let t := and(mul(xor({a},{b}),xor({c},{d})),{PAR:#x})"]
            val="xor(p,xor(shl(1,xor(p,xor(q,t))),shl(2,q)))"
            if mode=="inner":
                lines.append(f"    out := xor(out,shl({shift},{val}))")
            else:
                lines.append(f"    {name} := {val}")
            lines.append("   }")
        if mode=="full":
            lines.append("   out := xor(out,xor(x,xor(shl(2,xor(x,xor(y,z))),shl(4,y))))")
    lines.append("  }")
    return src[:begin]+"\n".join(lines)+"\n"+src[end:]

def main(output,frontier):
    sys.path.insert(0,"/trusted")
    from ratchet import evm_miter as V,evm_gas
    cfg=V.load_target(TARGET)
    f=json.loads(frontier.read_text())
    assert V.reference_hash(cfg)==DESCRIPTOR==f["ledger_record"]["reference_hash"]
    assert hashlib.sha256(cfg["reference"]).hexdigest()==RAW_HASH
    assert f["scope"]=="latest-final"
    check()
    compiler={"language":"Yul","optimize":False,"optimize_runs":200,"via_ir":False}
    base=V.compile_source(schedule_source(False,"inline-guard-parallel"),compiler)
    assert hashlib.sha256(base).hexdigest()=="106e8468ac8dd6de7bdea16f1e1b2272c2ed3bf892d1e9139c0bb8ebebf8d2cb"
    emit(stage="preserved_control",runtime_bytes=len(base),sha256=hashlib.sha256(base).hexdigest())
    # Preserve exact original candidate independently of new screens.
    (output/"preserved-20557.json").write_text(json.dumps({"format":"evm-equivalence-v1","target":TARGET,"source":schedule_source(False,"inline-guard-parallel"),"compiler":compiler,"bytecode":"0x"+base.hex()},indent=2)+"\n")
    candidates=[]
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        for mode in ("direct","inner","full"):
            for correction in ("boolean","sparse"):
                name=f"{mode}-{correction}"
                src=make_source(mode,correction)
                try:
                    code=V.compile_source(src,compiler)
                    assert V.compile_source(src,compiler)==code
                    if len(code)>2048:
                        emit(stage="screen",variant=name,status="oversize",runtime_bytes=len(code))
                        continue
                    V.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],anvil,V.target_limits(cfg["target"]))
                    rg,cg=V.measure_gas(cfg,code,anvil)
                    artifact={"format":"evm-equivalence-v1","target":TARGET,"source":src,"compiler":compiler,"bytecode":"0x"+code.hex()}
                    (output/(name+".json")).write_text(json.dumps(artifact,indent=2)+"\n")
                    emit(stage="screen",variant=name,status="corpus_pass",corpus_gas=cg,reference_corpus_gas=rg,runtime_bytes=len(code),corpus_cases=len(cfg["valid"])+len(cfg["behavior"]),sha256=hashlib.sha256(code).hexdigest(),source_rebuild=True,official_equivalence=False)
                    if 3500<=cg<=f["cutoff"] and code!=base:
                        candidates.append((mode,correction,cg,name,artifact))
                except Exception as e:
                    emit(stage="screen",variant=name,status="failed",error=(type(e).__name__+": "+str(e))[:1200])
    if not candidates:
        raise SystemExit("No new eligible hybrid candidate")
    # Prefer direct diagonal arithmetic (simpler algebra), then Boolean
    # correction, then lower measured corpus gas. Proof must still PASS.
    rank={"direct":0,"inner":1,"full":2}
    mode,correction,gas,name,artifact=min(candidates,key=lambda a:(rank[a[0]],a[1]!="boolean",a[2]))
    (output/"best.json").write_text(json.dumps(artifact,indent=2)+"\n")
    emit(stage="selected_for_proof",variant=name,corpus_gas=gas,cutoff=f["cutoff"],submission_ready=False)

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
