"""Research-only proof-first screen against accepted ML-DSA unpackZ #224.

No official checker modification. Candidate code is reconstructed from the
credited generator, retaining upstream MIT attribution. Full proof is gated
on gas eligibility and concrete differential tests.
"""
import ast
import hashlib
import json
import random
import re
from pathlib import Path
from ratchet import evm_miter as V, symbolic_evm as S

TARGET="mldsa-unpackz256-packed-evm"
FRONTIER=23296
CEILING=FRONTIER-770
BASE_BYTES=9328
SELECTOR=bytes.fromhex("7bdef709")
ROOT=Path("/input")

def emit(**row):
    print(json.dumps(row,sort_keys=True),flush=True)

def extract_generator(source):
    # The accepted artifact documents its exact assembler in line comments.
    lines=source.splitlines()
    start=lines.index("// import sys")
    end=next(i for i in range(start,len(lines)) if lines[i].startswith('object "'))
    gen="\n".join(l[3:] if l.startswith("// ") else "" for l in lines[start:end] if l.startswith("//"))
    # Treat fetched source as untrusted; compile only the explicitly pinned
    # credited generator, in the isolated read-only/no-network container.
    return gen

def build(gen,variant):
    if variant in ("shared","combined"):
        old="""        for half in range(2):
            a.dup('NH' if half else 'N')
            off = 4 + 18*pair + 9*half
            source = min(off, 2276)
            a.push(source); a.op('CALLDATALOAD')
            shift = 184-8*(off-source) - (0 if half else 5)
            a.push(abs(shift)); a.op('SHR' if shift >= 0 else 'SHL')
            if off != source:
                a.push((1 << (72 + (0 if half else 5))) - 1); a.op('AND')
            a.dup('hi' if half else 'lo'); a.op('MULMOD')
            a.dup('D4567' if half else 'D0123'); a.op('AND')
        a.op('OR', 'y')"""
        new="""        # Retain one input word for both windows. At the end of calldata
        # use the accepted bounded-load schedule (trailing bytes ignored).
        if 4 + 18*pair <= 2276:
            a.push(4 + 18*pair); a.op('CALLDATALOAD', 'raw')
            a.dup('N'); a.dup('raw'); a.push(179); a.op('SHR')
            a.dup('lo'); a.op('MULMOD'); a.dup('D0123'); a.op('AND', 'low')
            a.dup('NH'); a.dup('raw'); a.push(112); a.op('SHR')
            a.push((1<<72)-1); a.op('AND')
            a.dup('hi'); a.op('MULMOD'); a.dup('D4567'); a.op('AND')
            a.op('OR', 'y'); a.swap(1); a.op('POP')
        else:
            for half in range(2):
                a.dup('NH' if half else 'N')
                off = 4 + 18*pair + 9*half
                source = min(off, 2276)
                a.push(source); a.op('CALLDATALOAD')
                shift = 184-8*(off-source) - (0 if half else 5)
                a.push(abs(shift)); a.op('SHR' if shift >= 0 else 'SHL')
                if off != source:
                    a.push((1 << (72 + (0 if half else 5))) - 1); a.op('AND')
                a.dup('hi' if half else 'lo'); a.op('MULMOD')
                a.dup('D4567' if half else 'D0123'); a.op('AND')
            a.op('OR', 'y')"""
        if gen.count(old)!=1:raise ValueError("Gather generator differs from credited version")
        gen=gen.replace(old,new)
    if variant in ("norm_add","combined"):
        # r=(z+gamma1+78) mod 2^18 is an equivalent symmetric rotation,
        # including f=0, which maps to 78 rather than a false valid flag.
        old="a.dup('TK'); a.op('SUB'); a.dup('TM'); a.op('AND'); a.dup('TB'); a.op('ADD')"
        new="a.dup('TK'); a.op('ADD'); a.dup('TM'); a.op('AND'); a.dup('TB'); a.op('ADD')"
        if gen.count(old)!=1:raise ValueError("Norm generator differs from credited version")
        gen=gen.replace(old,new)
        gen=gen.replace("TK = paired((1 << 31) + (1 << 17) + 78)","TK = paired((1 << 17) + 78)")
    tree=ast.parse(gen)
    scope={"__name__":"research_generator"}
    exec(compile(tree,"credited_generator","exec"),scope)
    return scope["build"]()

def check_variant(code,reference,loaded,cases):
    limits=V.target_limits(loaded["target"])
    gas=[]
    for cd in cases:
        r=S.run_concrete(reference,cd,limits)
        c=S.run_concrete(code,cd,limits)
        if r[0]!=c[0] or (r[0] and r[1]!=c[1]):
            raise ValueError("Observable mismatch at calldata length %d"%len(cd))
        if c[0]:gas.append(c[2])
    if not gas:raise ValueError("No successful calldata")
    return {"concrete_cases":len(cases),"observed_success_gas_min":min(gas),"observed_success_gas_max":max(gas)}

def main():
    artifact=json.loads((ROOT/"baseline.json").read_text())
    if artifact["target"]!=TARGET:raise ValueError("Wrong target")
    raw=bytes.fromhex(artifact["bytecode"].removeprefix("0x"))
    if len(raw)!=BASE_BYTES:raise ValueError("Wrong credited size")
    gen=extract_generator(artifact["source"])
    if build(gen,"control")!=raw:raise ValueError("Credited generator reconstruction mismatch")
    loaded=V.load_target(TARGET)
    if loaded["target"]["min_step_delta"]!=770:raise ValueError("Unexpected policy")
    limit=loaded["target"].get("max_codesize",24576)
    ref=loaded["reference"]
    rng=random.Random(69803)
    cases=list(dict.fromkeys(list(loaded["valid"])+list(loaded["behavior"])+
       [SELECTOR+bytes(2304),SELECTOR+bytes([255])*2304,
        SELECTOR+bytes(rng.randrange(256) for _ in range(2304)),
        SELECTOR+bytes(rng.randrange(256) for _ in range(2304))+b"\xff"*37,
        SELECTOR+bytes(2303),b"\x00"*2308]))
    for variant in ("control","shared","norm_add","combined"):
        code=build(gen,variant)
        # Standalone reproducible Yul, exact runtime, pinned compiler.
        src='// SPDX-License-Identifier: MIT\n// Copyright (C) 2026 - ZKNOX\n'+            '\n'.join(artifact["source"].splitlines()[:5])+'\nobject "Research" { code { verbatim_0i_0o(hex"'+code.hex()+'") } }\n'
        compiled=V.compile_source(src,artifact["compiler"])
        if compiled!=code:raise ValueError("Compiler reconstruction mismatch")
        result=check_variant(code,ref,loaded,cases)
        eligible=result["observed_success_gas_max"]<=CEILING and len(code)<=limit
        emit(stage="screen",variant=variant,runtime_bytes=len(code),sha256=hashlib.sha256(code).hexdigest(),
             frontier=FRONTIER,ceiling=CEILING,observed_margin=CEILING-result["observed_success_gas_max"],
             eligible_for_proof_screen=eligible,official_equivalence=False,**result)
        if eligible and variant!="control":
            # No claim of official acceptance from this isolated diagnostic.
            emit(stage="proof_attempt",variant=variant)
            verdict=V.prove_equivalent(ref,code,limits=V.target_limits(loaded["target"]),target_id=TARGET)
            emit(stage="pinned_equivalence_diagnostic",variant=variant,result=str(verdict),official_acceptance=False)
    emit(stage="final",status="screen_complete",official_acceptance=False)
if __name__=="__main__":main()
