"""Research-only Falcon norm square sums using sparse self-convolution.

Derives from outcome_falcon.source("scalar"), which retains ZKNoxHQ
MIT attribution. The new convolution is an independent hypothesis.
No official checker change, external claim, wallet use or transaction.
"""
import argparse
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

TARGET="ethfalcon-normalize512-evm"
MAX=6144
MASK=(1<<256)-1
GROUPS=((0,2,6),(1,3,7),(4,9,11),(5,10,12),(8,13,15),(14,))
PAIR_GROUPS=tuple((4*i+j,4*i+j+2) for i in range(4) for j in range(2))

def constants(group):
    q=tuple(i-group[0] for i in group)
    d=tuple(32*i for i in q)
    if len(set(q))!=len(q) or d[-1]+26>256:raise ValueError("Layout")
    terms=[(16*(i+j),(1 if i==j else 2)*MAX**2,i==j)
           for a,i in enumerate(q) for j in q[a:]]
    for t in d:
        if any(pos==t and not diag or t<pos<t+26 for pos,_,diag in terms):
            raise ValueError("Diagonal overlap")
        if sum(value<<pos for pos,value,_ in terms if pos<t)>=1<<t:
            raise ValueError("Carry into diagonal")
    gather=sum(8191<<(16*i) for i in q)
    keep=sum(((1<<26)-1)<<i for i in d)
    fold=sum(1<<(d[-1]-i) for i in d)
    # Product of the selected diagonals and fold factor has digit
    # coefficients <= 3*6144^2 < 2^32 and 32-bit aligned positions.
    if len(q)*MAX**2>=1<<32:raise ValueError("Fold overflow")
    return gather,keep,fold,d[-1]

def square_group(word,group):
    a,b,c,shift=constants(group)
    x=(word>>(16*group[0]))&a
    return (((((x*x)&b)*c)&MASK)>>shift)&0xffffffff

def selfcheck():
    # Validate all 16 independent lanes, maximum possible contributions
    # into each diagonal, and fold digit carry bounds.
    rng=random.Random(698)
    values=[0,1,6143,6144]
    vectors=[0,sum(MAX<<(16*i) for i in range(16))]
    for i in range(16):
        for v in values:vectors.append(v<<(16*i))
    for _ in range(4096):
        vectors.append(sum(rng.randrange(MAX+1)<<(16*i) for i in range(16)))
    for groups in (GROUPS,PAIR_GROUPS):
        assert sorted(i for g in groups for i in g)==list(range(16))
        for g in groups:constants(g)
        for v in vectors:
            actual=sum(square_group(v,g) for g in groups)
            expect=sum(((v>>(16*i))&65535)**2 for i in range(16))
            if actual!=expect:raise ValueError("Sparse norm mismatch")
    # Explicit negative control: equally spaced three lanes have a cross
    # product on the central diagonal and must be rejected.
    try:constants((0,2,4))
    except ValueError:pass
    else:raise ValueError("Negative control was admitted")
    return {"vectors_per_layout":len(vectors),"layouts":2,"checks":2*len(vectors),
            "carry_bounds":"proved by integer upper bounds","official_equivalence":False}

def candidate(method):
    from research.ethpq.outcome_falcon import source
    groups=GROUPS if method.startswith("triple") else PAIR_GROUPS
    src=source("scalar")
    old="\n".join(f"    {{ let x := and(shr({16*k},v),65535) out := add(out,mul(x,x)) }}" for k in range(16))
    if src.count(old)!=1:raise ValueError("Unexpected scaffold")
    body=[]
    if method=="pair_loop":
        g=groups[0]
        a,b,c,s=constants(g)
        body.append("    for { let i := 0 } lt(i,4) { i := add(i,1) } {")
        for j in (0,1):
            x=f"and(shr({16*j},v),{a:#x})" if j else f"and(v,{a:#x})"
            body.append(f"      {{ let x := {x} out := add(out,and(shr({s},mul(and(mul(x,x),{b:#x}),{c:#x})),0xffffffff)) }}")
        body.extend(("      v := shr(64,v)","    }"))
    else:
        for g in groups:
            a,b,c,s=constants(g)
            x=f"and(shr({16*g[0]},v),{a:#x})" if g[0] else f"and(v,{a:#x})"
            if len(g)==1:
                body.append(f"    {{ let x := {x} out := add(out,mul(x,x)) }}")
            elif method=="triple_shift":
                # Alternative without a second wide variable-constant MUL.
                body.append(f"    {{ let x := {x} let p := mul(x,x)")
                for i in g:
                    d=32*(i-g[0])
                    term=f"and(shr({d},p),0x3ffffff)" if d else "and(p,0x3ffffff)"
                    body.append(f"      out := add(out,{term})")
                body.append("    }")
            else:
                body.append(f"    {{ let x := {x} out := add(out,and(shr({s},mul(and(mul(x,x),{b:#x}),{c:#x})),0xffffffff)) }}")
    return src.replace(old,"\n".join(body)).replace("FalconGuardedNorm","FalconSparseSquare")

def emit(**fields):print(json.dumps(fields,sort_keys=True),flush=True)

def prepare(path):
    from scripts.agent698.outcome_worker import read_frontiers,eligible_frontier
    evidence=selfcheck();emit(stage="math",**evidence)
    live,_,active,_=read_frontiers()
    if TARGET not in active or not eligible_frontier(live.get(TARGET),TARGET):
        raise SystemExit("No fresh eligible live frontier")
    variants=[]
    for method in ("triple_fold","triple_shift","pair_loop"):
        src=candidate(method)
        for opt in (False,True):
            variants.append({"name":method+("_opt" if opt else "_raw"),"source":src,
              "source_sha256":hashlib.sha256(src.encode()).hexdigest(),"compiler":{
                  "language":"Yul","optimize":opt,"optimize_runs":200,"via_ir":False}})
    path.write_text(json.dumps({"target":TARGET,"frontier":live[TARGET],"variants":variants},sort_keys=True))

def screen(path,prefer_exact=False):
    from ratchet import evm_miter as V,evm_gas
    req=json.loads(path.read_text())
    if req["target"]!=TARGET:raise ValueError("Wrong target")
    cfg=V.load_target(TARGET);limits=V.target_limits(cfg["target"])
    cutoff=req["frontier"]["cutoff"];cap=cfg["target"]["max_codesize"]
    best=None
    for variant in req["variants"]:
        name=variant["name"]
        if hashlib.sha256(variant["source"].encode()).hexdigest()!=variant["source_sha256"]:
            raise ValueError("Source changed")
        try:
            code=V.compile_source(variant["source"],variant["compiler"])
            if len(code)>cap:
                emit(stage="screen_rejected",variant=name,reason="code size",runtime_bytes=len(code),cap=cap)
                continue
            with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
                V.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],anvil,limits)
                ref,gas=V.measure_gas(cfg,code,anvil)
            emit(stage="screen",variant=name,gas=gas,reference_gas=ref,cutoff=cutoff,runtime_bytes=len(code),
                 corpus_cases=len(cfg["valid"])+len(cfg["behavior"]),
                 sha256=hashlib.sha256(code).hexdigest(),qualifies=gas<=cutoff,official_equivalence=False)
            if gas<=cutoff:
                # Favor structurally identical scalar expressions for the
                # proof-oriented experiment, rather than raw gas alone.
                rank=lambda g,v: (0 if not prefer_exact or "_exact_scalar" in v["name"] else 1,g)
                if best is None or rank(gas,variant)<rank(best[0],best[1]):best=(gas,variant,code)
        except (ValueError,RuntimeError,KeyError,AssertionError,OSError) as err:
            emit(stage="screen_rejected",variant=name,reason=str(err)[:600])
    if best:
        gas,v,code=best
        art={"format":"evm-equivalence-v1","target":TARGET,"source":v["source"],"compiler":v["compiler"],"bytecode":"0x"+code.hex()}
        file=Path("/tmp/falcon-sparse.json");file.write_text(json.dumps(art))
        emit(stage="proof_start",variant=v["name"],gas=gas)
        try:
            p=subprocess.run([sys.executable,"-B","-m","ratchet.run","evm-equivalence-v1",str(file)],capture_output=True,text=True,timeout=240,check=False)
            emit(stage="proof_end",variant=v["name"],exit_code=p.returncode,stdout=p.stdout[-16000:],stderr=p.stderr[-1200:],official_acceptance=False)
        except subprocess.TimeoutExpired:
            emit(stage="proof_timeout",variant=v["name"],official_acceptance=False)
    emit(stage="final",screen_complete=True,qualifying_measured_candidate=best is not None,official_acceptance=False)

if __name__=="__main__":
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--self-test",action="store_true");g.add_argument("--prepare",type=Path);g.add_argument("--screen",type=Path)
    a=p.parse_args()
    if a.self_test:emit(**selfcheck())
    elif a.prepare:prepare(a.prepare)
    else:screen(a.screen)
