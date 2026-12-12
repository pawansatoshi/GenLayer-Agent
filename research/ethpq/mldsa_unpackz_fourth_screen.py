"""Fourth pass: repair stack depth and screen exact bounded-window tail loads.

Research-only. Preserve accepted #224 arithmetic and all observable behavior.
The fixed accepted expression DAG has little stack scheduling slack; do not
claim eligibility until measured against the published frontier.
"""
import ast
import hashlib
import json
import random
from ratchet import evm_miter as V
from mldsa_unpackz_screen import (TARGET,FRONTIER,CEILING,BASE_BYTES,SELECTOR,ROOT,
                                  emit,extract_generator,build,check_variant)

def change(gen,variant):
    def replace(a,b):
        nonlocal gen
        if gen.count(a)!=1:raise ValueError("Unexpected pinned generator pattern: "+a)
        gen=gen.replace(a,b)
    if variant in ("norm_aligned","combined","combined_direct"):
        # SIGN_RUN is needed while u and w are both live. Bring it one
        # position closer to the top; HIGH_RESIDUES remains within DUP16.
        replace("(BASE, 'BASE'), (SIGN_RUN, 'SIGN_RUN'), (HIGH_RESIDUES, 'HIGH_RESIDUES'),",
                "(BASE, 'BASE'), (HIGH_RESIDUES, 'HIGH_RESIDUES'), (SIGN_RUN, 'SIGN_RUN'),")
        replace("BASE = paired((1 << 31) + (1 << 17))",
                "BASE = paired((1 << 31) + 262065)")
        replace("TK = paired((1 << 31) + (1 << 17) + 78)",
                "TK = paired(130993)")
        replace("TB = paired((1 << 31) - 157)",
                "TB = paired((1 << 31) - 261987)")
        replace("a.dup('BASE'); a.op('SUB', 'w')",
                "a.dup('BASE'); a.op('SUB', 'u')\n        a.dup('TK'); a.dupn(2); a.op('SUB', 'w')")
        replace("a.dupn(2); a.op('SUB', 'p')","a.swap(1); a.op('SUB', 'p')")
        replace("a.dup('TK'); a.op('SUB'); a.dup('TM'); a.op('AND'); a.dup('TB'); a.op('ADD')",
                "a.dup('TM'); a.op('AND'); a.dup('TB'); a.op('ADD')")
        replace("a.op('AND', 'acc')","a.op('OR', 'acc')")
        replace("a.op('NOT'); a.push(SIGN, 'SIGN');","a.push(SIGN, 'SIGN');")
    if variant in ("msize","combined","msize_direct","combined_direct"):
        replace("'MLOAD': 0x51, 'MSTORE': 0x52,","'MLOAD': 0x51, 'MSTORE': 0x52, 'MSIZE': 0x59,")
        replace("dst = 64 * pair","dst = 28 + 64 * pair")
        # Low store ends at 60+64*pair. Rounded memory size is exactly
        # 64+64*pair, the address of the staggered high store.
        replace("a.push(dst + 36); a.op('MSTORE')","a.op('MSIZE'); a.op('MSTORE')")
        replace("a.push(8192); a.op('MSTORE')","a.push(8192 + 28); a.op('MSTORE')")
        replace("a.push(NW * 32 + 32); a.push(0); a.op('RETURN')",
                "a.push(NW * 32 + 32); a.push(28); a.op('RETURN')")
    if variant in ("direct_tail","msize_direct","combined_direct"):
        # SHR selects only the intended window. Direct tail loads may read
        # beyond the payload but no trailing bit survives the fixed shift.
        replace("source = min(off, 2276)","source = off")
    return gen

def compile_one(gen,variant,artifact):
    env={"__name__":"research_generator"}
    exec(compile(ast.parse(change(gen,variant)),"pinned_generator","exec"),env)
    code=env["build"]()
    src="\n".join(artifact["source"].splitlines()[:5])+"\n// Research: prior art pq-ratchets #224\nobject \"Research\" { code { verbatim_0i_0o(hex\""+code.hex()+"\") } }\n"
    if V.compile_source(src,artifact["compiler"])!=code:raise ValueError("Compiler reconstruction failed")
    return code

def check_scalar():
    for f in range(1<<18):
        u=(1<<31)+262065-f
        w=u-130993
        p=(w-((w>>18)&8191))&((1<<23)-1)
        invalid=((u&((1<<18)-1))+(1<<31)-261987)>>31
        if p!=(131072-f)%8380417 or bool(invalid)==(79<=f<=262065):
            raise ValueError("Aligned norm identity failed")
    emit(stage="scalar_identity",exhaustive_inputs=1<<18,result="pass")

def main():
    check_scalar()
    artifact=json.loads((ROOT/"baseline.json").read_text())
    if artifact["target"]!=TARGET:raise ValueError("Wrong target")
    raw=bytes.fromhex(artifact["bytecode"].removeprefix("0x"))
    gen=extract_generator(artifact["source"])
    if len(raw)!=BASE_BYTES or build(gen,"control")!=raw:raise ValueError("Credited generator mismatch")
    loaded=V.load_target(TARGET)
    if loaded["target"]["min_step_delta"]!=770:raise ValueError("Policy mismatch")
    ref=loaded["reference"]
    limit=loaded["target"].get("max_codesize",24576)
    rng=random.Random(69805)
    def payload():return SELECTOR+bytes(rng.randrange(256) for _ in range(2304))
    def uniform(f):return SELECTOR+sum(f<<(18*i) for i in range(1024)).to_bytes(2304,"little")
    cases=list(dict.fromkeys(list(loaded["valid"])+list(loaded["behavior"])+
        [uniform(f) for f in (0,78,79,131071,131072,131073,262065,262066,262143)]+
        [payload() for _ in range(4)]+[payload()+b"\xff"*37,SELECTOR+bytes(2303),b"\x00"*2308]))
    eligible=[]
    for variant in ("msize","norm_aligned","combined","direct_tail","msize_direct","combined_direct"):
        try:
            code=compile_one(gen,variant,artifact)
            result=check_variant(code,ref,loaded,cases)
        except (ValueError,IndexError,KeyError,AssertionError) as e:
            if variant=="msize":raise
            emit(stage="screen_rejected",variant=variant,reason=str(e),official_equivalence=False)
            continue
        gas=result["observed_success_gas_max"]
        qualifies=gas<=CEILING and len(code)<=limit
        emit(stage="screen",variant=variant,runtime_bytes=len(code),sha256=hashlib.sha256(code).hexdigest(),
             frontier=FRONTIER,ceiling=CEILING,observed_margin=CEILING-gas,eligible_for_proof_screen=qualifies,
             official_equivalence=False,**result)
        if qualifies and variant!="control":eligible.append((gas,variant,code))
    if eligible:
        _,variant,code=min(eligible,key=lambda x:x[0])
        emit(stage="proof_attempt",variant=variant)
        verdict=V.prove_equivalent(ref,code,limits=V.target_limits(loaded["target"]),target_id=TARGET)
        emit(stage="pinned_equivalence_diagnostic",variant=variant,result=str(verdict),official_acceptance=False)
    emit(stage="final",status="screen_complete",qualifying_candidates=len(eligible),official_acceptance=False)

if __name__=="__main__":main()
