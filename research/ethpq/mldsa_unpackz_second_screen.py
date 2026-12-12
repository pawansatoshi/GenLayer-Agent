"""Second pass, independent research only. Reuse the credited #224 generator.
No changes to official verification or acceptance conditions."""
import ast
import hashlib
import json
import random
from pathlib import Path
from ratchet import evm_miter as V, symbolic_evm as S
from mldsa_unpackz_screen import (TARGET, FRONTIER, CEILING, BASE_BYTES,
    SELECTOR, ROOT, emit, extract_generator, build, check_variant)

TERMS=(
    (120,143,0x1,0xffff03),
    (50,127,0x4000000000000000000100,0xf0ff3f0000000003f3fc3c000000000000000),
    (16,95,0x400000000000000000000000000000001,0x303fffc00000000000000000000000000000000ffff0300000000),
    (0,55,0x4000000000000000000100000000000000000004000000000000000,0x303fffc000000000f0ff3f0000000003f3fc3c00000000000000000000000),
)

def changed_generator(gen,variant):
    if variant in ("ordinary_gather","ordinary_dual"):
        begin=gen.index("        for half in range(2):")
        end=gen.index("        a.op('OR', 'y')",begin)+len("        a.op('OR', 'y')")
        replacement="""        # Each ordinary product selects a bounded input window and
        # projects only the proven destination bits. Near calldata end
        # use a bounded load and explicit mask, ignoring trailing data.
        for term,(lo,hi,k,d) in enumerate(TERMS):
            width=hi-lo+1
            off=4+18*pair+18-(hi+1)//8
            source=min(off,2276)
            shift=256-width-8*(off-source)
            a.push(source); a.op('CALLDATALOAD')
            a.push(abs(shift)); a.op('SHR' if shift>=0 else 'SHL')
            if off!=source:
                a.push((1<<width)-1); a.op('AND')
            if k!=1:
                a.push(k); a.op('MUL')
            a.push(d); a.op('AND')
            if term:
                a.op('OR')
        a.st[-1]='y'"""
        gen=gen[:begin]+replacement+gen[end:]
        old="""(D4567, 'D4567'), (M3H, 'hi'), (NH, 'NH'), (D0123, 'D0123'), (M3 >> 5, 'lo'), (N, 'N'),"""
        if gen.count(old)!=1:raise ValueError("Unexpected original gather constants")
        gen=gen.replace(old,"")
    if variant in ("dual_norm","ordinary_dual","dual_norm_hoisted"):
        # For w = 2^31+z, the two additions stay within 32-bit lanes.
        # Bit 31 of (w+130993) XOR (w-130994) is set exactly on
        # -130993 <= z <= 130993. Both operations have no lane carries.
        old="(TK, 'TK'), (TB, 'TB'), (TM, 'TM'),"
        if gen.count(old)!=1:raise ValueError("Unexpected norm constants")
        gen=gen.replace(old,"(paired(130993), 'PLUS'), (paired(130994), 'MINUS'),")
        old="a.dup('TK'); a.op('SUB'); a.dup('TM'); a.op('AND'); a.dup('TB'); a.op('ADD')"
        new="a.dupn(1); a.dup('PLUS'); a.op('ADD'); a.swap(1); a.dup('MINUS'); a.swap(1); a.op('SUB'); a.op('XOR')"
        if variant=="dual_norm_hoisted":
            # Addition of the negative bound is equivalent modulo 2^256
            # only with independent lane borrow prevented. Use the exact
            # per-lane subtraction in the other variant; this one changes
            # the accumulator polarity only (OR of failures).
            new+="; a.op('NOT')"
            gen=gen.replace("a.op('AND', 'acc')","a.op('OR', 'acc')").replace("a.op('NOT'); a.push(SIGN, 'SIGN')","a.push(SIGN, 'SIGN')")
        if gen.count(old)!=1:raise ValueError("Unexpected original norm sequence")
        gen=gen.replace(old,new)
    return gen

def compile_variant(gen,variant,artifact):
    changed=changed_generator(gen,variant)
    env={"__name__":"research_generator","TERMS":TERMS}
    exec(compile(ast.parse(changed),"pinned_generator","exec"),env)
    code=env["build"]()
    header="\n".join(artifact["source"].splitlines()[:5])
    source=header+"\n// Prior art: pq-ratchets #224; research-only second pass.\nobject \"Research\" { code { verbatim_0i_0o(hex\""+code.hex()+"\") } }\n"
    if V.compile_source(source,artifact["compiler"])!=code:
        raise ValueError("Pinned compiler reconstruction mismatch")
    return code

def main():
    artifact=json.loads((ROOT/"baseline.json").read_text())
    if artifact["target"]!=TARGET:raise ValueError("Wrong credited target")
    raw=bytes.fromhex(artifact["bytecode"].removeprefix("0x"))
    gen=extract_generator(artifact["source"])
    if len(raw)!=BASE_BYTES or build(gen,"control")!=raw:
        raise ValueError("Credited generator reconstruction mismatch")
    loaded=V.load_target(TARGET)
    if loaded["target"]["min_step_delta"]!=770:raise ValueError("Policy mismatch")
    limit=loaded["target"].get("max_codesize",24576)
    ref=loaded["reference"]
    rng=random.Random(69804)
    def payload():return SELECTOR+bytes(rng.randrange(256) for _ in range(2304))
    def uniform(f):return SELECTOR+sum(f<<(18*i) for i in range(1024)).to_bytes(2304,"little")
    cases=list(dict.fromkeys(list(loaded["valid"])+list(loaded["behavior"])+
          [uniform(f) for f in (0,78,79,131071,131072,131073,262065,262066,262143)]+
          [payload() for _ in range(4)]+[payload()+b"\xff"*37,SELECTOR+bytes(2303),b"\x00"*2308]))
    results=[]
    for variant in ("control","ordinary_gather","dual_norm","ordinary_dual","dual_norm_hoisted"):
        try:
            code=compile_variant(gen,variant,artifact)
            result=check_variant(code,ref,loaded,cases)
        except (ValueError,IndexError,KeyError,AssertionError) as e:
            if variant=="control":raise
            emit(stage="screen_rejected",variant=variant,reason=str(e),official_equivalence=False)
            continue
        gas=result["observed_success_gas_max"]
        eligible=gas<=CEILING and len(code)<=limit
        emit(stage="screen",variant=variant,runtime_bytes=len(code),
             sha256=hashlib.sha256(code).hexdigest(),frontier=FRONTIER,ceiling=CEILING,
             observed_margin=CEILING-gas,eligible_for_proof_screen=eligible,
             official_equivalence=False,**result)
        if eligible and variant!="control":results.append((gas,variant,code))
    if results:
        _,variant,code=min(results,key=lambda x:x[0])
        emit(stage="proof_attempt",variant=variant)
        verdict=V.prove_equivalent(ref,code,limits=V.target_limits(loaded["target"]),target_id=TARGET)
        emit(stage="pinned_equivalence_diagnostic",variant=variant,result=str(verdict),official_acceptance=False)
    emit(stage="final",status="screen_complete",qualifying_candidates=len(results),official_acceptance=False)

if __name__=="__main__":main()
