"""Proof-friendly Boolean-only 3-lane, 16-bit tile sumcheck research.
MIT; upstream leanEthereum/leanPCS@38432076; prior art accepted PR 152.
Independent K=1/2/4/8 residue schedules. No modifications to stock checker.
"""
import hashlib
import json
import random
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paired_residue import M, M128, TARGET, DESCRIPTOR, RAW_HASH, oracle, emit, source, schedule_source

L = (1<<80)-1
MASK = M | (M<<80) | (M<<160)
TILE = 0xffff | (0xffff<<80) | (0xffff<<160)
RES = sum(1<<(80*j+16*i) for j in range(3) for i in range(4))
OUTMASK = M | (M<<128)

def pack(a):
    x,y=a&M,a>>64
    return x|(y<<80)|((x^y)<<160)

def prep(a,k):
    a=pack(a)
    rows=[]
    for i in range(16):
        v=(a>>i)&RES
        for shift in (1,2,4,8):
            v |= v<<shift
        rows.append(v<<(i%k))
    return rows

def tile(b,rows,k):
    b &= TILE
    b |= b<<16
    b |= b<<32
    acc=0
    for group in reversed(range(16//k)):
        acc <<= k
        for j in range(k):
            acc ^= rows[group*k+j] & (b<<j)
    return acc

def reduce(p):
    h=p>>64
    v=h^(h>>63)^(h>>61)^(h>>60)
    return (p^v^(v<<1)^(v<<3)^(v<<4))&M

def field(rows,b,k):
    b=pack(b)
    lo=hi=0
    for t in reversed(range(4)):
        q=tile(b>>(16*t),rows,k)
        p0,p1,p2=q&L,(q>>80)&L,(q>>160)&L
        lo=(lo<<16)^p0^p1
        hi=(hi<<16)^p2^p0^p1^(p1<<1)
    return reduce(lo)|(reduce(hi)<<64)

def model(k):
    for i in range(128):
        a=1<<i
        rows=prep(a,k)
        for j in range(128):
            assert field(rows,1<<j,k)==oracle(a,1<<j)
    rng=random.Random(698)
    for i in range(2048):
        a,b,c=(rng.getrandbits(128) for _ in range(3))
        rows=prep(a,k)
        assert field(rows,b,k)==oracle(a,b)
        assert field(rows,c^field(rows,b,k),k)==oracle(a,c^oracle(a,b))
    emit(stage="boolean_model",k=k,basis=16384,random_rounds=2048)

def yul(k):
    # Keep the previously screened exact ABI and transcript. Replace only
    # field operations and alpha preprocessing, with a disjoint memory region.
    src=schedule_source(True,"inline-guard-parallel")
    start=src.index("  function rp(")
    end=src.index("  if or(lt(calldatasize()",start)
    lines=["  function tile(b) -> acc {",
           f"   b := and(b,{TILE:#x})",
           "   b := or(b,shl(16,b))","   b := or(b,shl(32,b))"]
    for j in range(k):
        lines.append(f"   let b{j} := shl({j},b)")
    for group in reversed(range(16//k)):
        if group != 16//k-1:
            lines.append(f"   acc := shl({k},acc)")
        for j in range(k):
            lines.append(f"   acc := xor(acc,and(b{j},mload({0x200+32*(group*k+j):#x})))")
    lines.append("  }")
    lines += ["  function field(b) -> out {",
              f"   let x := and(b,{M:#x})","   let y := shr(64,b)",
              "   b := or(x,or(shl(80,y),shl(160,xor(x,y))))",
              "   let raw := 0"]
    for t in reversed(range(4)):
        if t!=3: lines.append("   raw := shl(16,raw)")
        lines += ["   {",f"    let q := tile(shr({16*t},b))",
                  f"    let p0 := and(q,{L:#x})",f"    let p1 := and(shr(80,q),{L:#x})",
                  f"    let p2 := and(shr(160,q),{L:#x})",
                  "    let lo := xor(p0,p1)",
                  "    let hi := xor(xor(p2,lo),shl(1,p1))",
                  "    raw := xor(raw,or(lo,shl(128,hi)))","   }"]
    lines += [
        f"   let hi := and(shr(64,raw),{OUTMASK:#x})",
        f"   let v := xor(hi,xor(and(shr(63,hi),{(1|(1<<128)):#x}),xor(and(shr(61,hi),{(7|(7<<128)):#x}),and(shr(60,hi),{(15|(15<<128)):#x}))))",
        f"   let r := and(xor(raw,xor(v,xor(shl(1,v),xor(shl(3,v),shl(4,v))))),{OUTMASK:#x})",
        f"   out := or(and(r,{M:#x}),shr(64,and(r,{(M<<128):#x})))","  }"]
    src=src[:start]+"\n".join(lines)+"\n"+src[end:]
    start=src.index("   let B := ")
    end=src.index("   running :=",start)
    lines=[f"   let x := and(alpha,{M:#x})","   let y := shr(64,alpha)",
           "   let B := or(x,or(shl(80,y),shl(160,xor(x,y))))"]
    for i in range(16):
        lines += ["   {",f"    let v := and(shr({i},B),{RES:#x})"]
        for shift in (1,2,4,8):
            lines.append(f"    v := or(v,shl({shift},v))")
        lines += [f"    mstore({0x200+32*i:#x},shl({i%k},v))","   }"]
    return src[:start]+"\n".join(lines)+"\n"+src[end:]

def main(output,frontier):
    sys.path.insert(0,"/trusted")
    from ratchet import evm_miter as V,evm_gas
    cfg=V.load_target(TARGET); f=json.loads(frontier.read_text())
    assert V.reference_hash(cfg)==DESCRIPTOR==f["ledger_record"]["reference_hash"]
    assert hashlib.sha256(cfg["reference"]).hexdigest()==RAW_HASH
    assert f["scope"]=="latest-final"
    best=None
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        for k in (1,2,4,8):
            model(k)
            compiler={"language":"Yul","optimize":False,"optimize_runs":200,"via_ir":False}
            name=f"boolean-k{k}"
            src=yul(k)
            try:
                code=V.compile_source(src,compiler)
                assert V.compile_source(src,compiler)==code
                if len(code)>2048:
                    emit(stage="screen",variant=name,status="oversize",runtime_bytes=len(code))
                    continue
                V.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],anvil,V.target_limits(cfg["target"]))
                rg,cg=V.measure_gas(cfg,code,anvil)
                art={"format":"evm-equivalence-v1","target":TARGET,"source":src,"compiler":compiler,"bytecode":"0x"+code.hex()}
                (output/(name+".json")).write_text(json.dumps(art,indent=2)+"\n")
                emit(stage="screen",variant=name,status="corpus_pass",corpus_gas=cg,reference_corpus_gas=rg,runtime_bytes=len(code),corpus_cases=len(cfg["valid"])+len(cfg["behavior"]),sha256=hashlib.sha256(code).hexdigest(),source_rebuild=True,official_equivalence=False)
                if best is None or cg<best[0]:
                    best=(cg,name,art)
            except Exception as e:
                emit(stage="screen",variant=name,status="failed",error=(type(e).__name__+": "+str(e))[:1200])
    if best is None:
        raise SystemExit("No screened Boolean candidate")
    gas,name,art=best
    (output/"best.json").write_text(json.dumps(art,indent=2)+"\n")
    emit(stage="best",variant=name,corpus_gas=gas,cutoff=f["cutoff"],eligible_for_proof=3500<=gas<=f["cutoff"],submission_ready=False)
    if not 3500<=gas<=f["cutoff"]:
        raise SystemExit("Boolean candidate outside cutoff")

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
