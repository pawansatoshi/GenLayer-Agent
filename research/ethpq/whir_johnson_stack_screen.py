"""Bounded, exact stack superoptimization of public accepted WHIR control.

Only rewrites contiguous stack manipulation and neutral commutative swaps.
Each replaced segment must produce the identical symbolic stack. The sole
known static branch is relocated; unexpected control flow fails closed.
This is defensive equivalence research, not an acceptance claim.
"""
import hashlib,json,itertools,sys,time
from collections import Counter,deque
from pathlib import Path
TARGET="whir-johnson128-coset8-evm"
HASH="0e96cf60faaf6ff97c9769a4a92ffb519c0d329fd79fa5aec34495bd2ecfe2c9"
COMM={1,2,20,22,23,24}
def emit(**x):print(json.dumps(x,sort_keys=True),flush=True)
def parse(code):
    i=0;out=[]
    while i<len(code):
        pc=i;o=code[i];i+=1
        n=o-95 if 96<=o<=127 else 0
        if i+n>len(code):raise ValueError("truncated push")
        out.append((pc,o,code[i:i+n]));i+=n
    return out
def pack(ins):return b"".join(bytes([o])+p for _,o,p in ins)
def stackop(o):return o==80 or 128<=o<=159
def apply(st,o):
    if o==80:return st[:-1]
    if 128<=o<=143:return st+(st[-(o-127)],)
    n=o-143
    a=list(st);a[-1],a[-1-n]=a[-1-n],a[-1];return tuple(a)
def cost(seq):return sum(2 if o==80 else 3 for o in seq)
def stackeq(seq,other):
    a=b=tuple(range(40))
    for o in seq:a=apply(a,o)
    for o in other:b=apply(b,o)
    return a==b
def optimize_run(seq):
    # Exact symbolic transformations on independent inputs. Search short
    # replacements of each window; generic identities, not test vectors.
    best=list(seq);i=0
    while i<len(best):
        changed=False
        for size in range(min(7,len(best)-i),1,-1):
            old=best[i:i+size];initial=tuple(range(40));goal=initial
            for o in old:goal=apply(goal,o)
            if goal==initial:
                best[i:i+size]=[];changed=True;break
            # Search for a smaller exact program. Restrict to top live
            # positions touched by the original window, at most 16.
            # One/two-op search plus bounded three-op beam for long runs.
            ops=[80]+list(range(128,160))
            cand=None
            for o in ops:
                a=apply(initial,o)
                if a==goal and cost([o])<cost(old):cand=[o];break
            if cand is None and size>=3:
                for o in ops:
                    a=apply(initial,o)
                    for p in ops:
                        if abs(len(apply(a,p))-len(goal))==0 and apply(a,p)==goal and cost([o,p])<cost(old):
                            cand=[o,p];break
                    if cand is not None:break
            if cand is None and size>=5:
                # Restrict candidate opcodes to the original depths, adjacent
                # depths and POP, bounding enumeration to a few thousand.
                pool=sorted({80,*old,*[n for o in old if o!=80 for n in (o-1,o+1) if 128<=n<=159]})
                for a,b,c in itertools.product(pool,repeat=3):
                    if cost([a,b,c])>=cost(old):continue
                    if apply(apply(apply(initial,a),b),c)==goal:cand=[a,b,c];break
            if cand is not None:
                assert stackeq(old,cand)
                best[i:i+size]=cand;changed=True;break
        if changed:i=max(0,i-2)
        else:i+=1
    assert stackeq(seq,best)
    return best
def transform(code,mode):
    ins=parse(code)
    branches=[i for i,(_,o,_) in enumerate(ins) if o in (86,87,91)]
    assert len(branches)==2
    jump,dest=branches
    assert ins[jump][1]==87 and ins[dest][1]==91 and ins[jump-1][1]==97
    assert int.from_bytes(ins[jump-1][2],"big")==ins[dest][0]
    original_dest=ins[dest][0]
    # No PC/MSIZE/GAS or dynamic jumps in control, and all memory/return
    # and arithmetic operations remain in the original order.
    assert not any(o in (56,57,58,88,89,90,86) for _,o,_ in ins)
    out=[];i=0;count=0;estimated=0
    while i<len(ins):
        pc,o,p=ins[i]
        if mode in ("stack","combined") and stackop(o):
            j=i
            while j<len(ins) and stackop(ins[j][1]):j+=1
            old=[v[1] for v in ins[i:j]]
            new=optimize_run(old)
            if old!=new:
                estimated+=cost(old)-cost(new);count+=1
            out.extend((None,v,b"") for v in new);i=j;continue
        out.append((pc,o,p));i+=1
    # Remove SWAP1 directly before commutative operation. No operand value
    # assumption; all binary operators here are 256-bit and commutative.
    if mode in ("comm","combined"):
        new=[];i=0
        while i<len(out):
            if i+1<len(out) and out[i][1]==144 and out[i+1][1] in COMM:
                estimated+=3;count+=1;i+=1
            new.append(out[i]);i+=1
        out=new
    ptr=0;new_dest=None
    for pc,o,p in out:
        if pc==original_dest:new_dest=ptr
        ptr+=1+len(p)
    assert new_dest is not None
    out=[(pc,o,new_dest.to_bytes(2,"big") if pc==ins[jump-1][0] else p) for pc,o,p in out]
    result=pack(out)
    assert len(result)<=len(code)
    return result,count,estimated
def main(control,out):
    a=json.loads(control.read_text());code=bytes.fromhex(a["bytecode"].removeprefix("0x"))
    assert a["target"]==TARGET and hashlib.sha256(code).hexdigest()==HASH
    counts=Counter(o for _,o,_ in parse(code))
    emit(stage="opcode_profile",runtime_bytes=len(code),mul=counts[2],add=counts[1],sub=counts[3],dup=sum(counts[i] for i in range(128,144)),swap=sum(counts[i] for i in range(144,160)),pop=counts[80],mload=counts[81],mstore=counts[82],keccak=counts[32])
    # Negative control: SWAP1 cannot be erased before SUB.
    assert not stackeq([144],[])
    from ratchet import evm_miter as V,evm_gas
    cfg=V.load_target(TARGET);limits=V.target_limits(cfg["target"])
    control_code=V.compile_source(a["source"],a["compiler"]);assert control_code==code
    best=None
    for mode in ("stack","comm","combined"):
        t=time.monotonic();candidate,n,saving=transform(code,mode)
        if candidate==code:
            emit(stage="unchanged",variant=mode,rewrites=n);continue
        # Retain attribution and provenance of the accepted architecture.
        src="// SPDX-License-Identifier: MIT\n// Derived from accepted MuncleUscles/pq-ratchets PR #292, artifact whir-johnson128-coset8-overlapping-packed-3811.json (MIT).\n// Research-only exact stack peephole transformations; original arithmetic unchanged.\nobject \"WhirStackResearch\" { code { verbatim_0i_0o(hex\""+candidate.hex()+"\") } }"
        art=dict(format="evm-equivalence-v1",target=TARGET,source=src,compiler=a["compiler"],bytecode="0x"+candidate.hex())
        assert V.compile_source(src,a["compiler"])==candidate
        with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
            V.corpus_precheck(cfg["reference"],candidate,cfg["valid"]+cfg["behavior"],anvil,limits)
            ref,gas=V.measure_gas(cfg,candidate,anvil)
        emit(stage="screen",variant=mode,rewrites=n,estimated_instruction_saving=saving,gas=gas,gas_saved=3811-gas,runtime_bytes=len(candidate),sha256=hashlib.sha256(candidate).hexdigest(),corpus_cases=len(cfg["valid"])+len(cfg["behavior"]),seconds=round(time.monotonic()-t,3),indicative_qualifies=1500<=gas<=3181)
        (out/(mode+".json")).write_text(json.dumps(art))
        if best is None or gas<best[0]:best=(gas,mode,art)
    if best:
        from whir_johnson_screen import proof
        passed=proof(best[2],best[1],out)
        emit(stage="final",best_gas=best[0],best_variant=best[1],stock_local_proof_passed=passed,official_acceptance=False,qualifying_candidate=False,limitation="No fresh frontier in this offline microarchitecture diagnostic; no submission.")
    else:emit(stage="final",best_gas=3811,qualifying_candidate=False,official_acceptance=False)
if __name__=="__main__":main(Path(sys.argv[1]),Path(sys.argv[2]))
