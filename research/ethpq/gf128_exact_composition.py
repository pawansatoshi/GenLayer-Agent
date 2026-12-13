# Adapted from our pinned independent proof at 613e38242d2647e0bf2b3d43efa20e44259245a4; not a hosted checker modification.
"""Research-only compositional check of the exact certified GF kernel.

No changes to the pinned official package or official acceptance rules.
The kernel summary is used only after proving its input domain at each
symbolic call site. UNKNOWN is not a proof; all outcome pairs are required.
"""
import hashlib
import json
import time
from pathlib import Path
from collections import Counter

import z3
from ratchet import symbolic_evm as S, evm_miter as V, evm_gas
from coset_evm_polynomial_link import EXPECTED, M, LANES, WORD, identify

def emit(**row):
    print(json.dumps({"official_equivalence":False,**row},sort_keys=True),flush=True)

def rebuild():
    # Test the exact artifact currently submitted to PR 522, not a regenerated approximation.
    artifact=json.loads(Path("/input/artifact.json").read_text())
    target="leanpcs-gf128-mulfield-coset8-evm"
    if artifact["target"]!=target:
        raise ValueError("Wrong target")
    code=bytes.fromhex(artifact["bytecode"].removeprefix("0x"))
    if len(code)!=959 or hashlib.sha256(code).hexdigest()!=EXPECTED:
        raise ValueError("Wrong submitted bytecode")
    loaded=V.load_target(target)
    V.check_codesize(loaded["target"],code,"Candidate")
    V.check_source(loaded["target"],artifact,code)
    if V.compile_source(artifact["source"],artifact["compiler"])!=code:
        raise ValueError("Exact source rebuild differs")
    emit(stage="exact_artifact_rebuilt",bytecode_sha256=EXPECTED)
    return code,loaded

def decide(formulas,timeout=5000,rlimit=5000000):
    solver=z3.SolverFor("QF_BV")
    solver.set("timeout",timeout)
    solver.set("rlimit",rlimit)
    solver.add(*formulas)
    started=time.monotonic()
    result=solver.check()
    return {"result":str(result),"seconds":round(time.monotonic()-started,3),
            "reason":solver.reason_unknown() if result==z3.unknown else None}

def clmul(a,b):
    # Exact 64x64 binary-polynomial multiplication, no integer multiplication.
    # A 127-bit result suffices; the top bit of each 128-bit lane is zero.
    b=z3.ZeroExt(63,b)
    terms=[(z3.SignExt(126,z3.Extract(i,i,a)) & (b<<i)) for i in range(64)]
    while len(terms)>1:
        terms=[terms[i]^terms[i+1] for i in range(0,len(terms),2)]
    return z3.ZeroExt(1,terms[0])

def summary(a,B):
    a=z3.Extract(63,0,S.bv(a))
    B=S.bv(B)
    return z3.Concat(clmul(a,z3.Extract(255,192,B)),
                     clmul(a,z3.Extract(127,64,B)))

def main():
    code,loaded=rebuild()
    block,layout,retpc,mul=identify(code)
    entry=block[0][0]
    # Confirm the certified region is straight-line and cannot reach memory,
    # external state, a branch or another function before the final JUMP.
    allowed={0x02,0x16,0x17,0x18,0x1b,0x1c,0x50,0x5b}
    if (block[-1][1]!=0x56 or
        any(op not in allowed and not 0x5f<=op<=0x9f for _,op,_ in block[:-1])):
        raise ValueError("Unexpected kernel side effects")
    if block[-1][0]!=len(code)-1:
        raise ValueError("Expected terminal kernel block")
    emit(stage="kernel_identity",bytecode_sha256=EXPECTED,entry=entry,
         instructions=len(block),layout=layout,polynomial_certificate="passed")
    limits=V.target_limits(loaded["target"])
    shared=S.Shared(S.Calldata())
    domain_rows=[]
    class Composed(S.Machine):
        def jump(self,st,dest):
            dest=super().jump(st,dest)
            if dest!=entry:
                return dest
            if len(st.stack)<3:
                raise ValueError("Kernel stack too short")
            args=dict(zip(layout,st.stack[-3:]))
            a,B,ret=args["a"],args["B"],args["ret"]
            # Original B has two 64-bit lanes at offsets 64 and 192.
            # Verify the forbidden bits are all zero for every feasible input.
            invalid=z3.Or((S.bv(a)&(WORD^M))!=0,
                          (S.bv(B)&(WORD^(LANES<<64)))!=0)
            bad=z3.simplify(invalid,flat=False)
            verdict=({"result":"unsat","seconds":0,"reason":None}
                     if z3.is_false(bad) else
                     decide(shared.axioms()+list(st.path)+[bad]))
            row={"call":len(domain_rows)+1,"return_pc":ret if isinstance(ret,int) else None,**verdict}
            domain_rows.append(row)
            emit(stage="symbolic_call_domain",**row)
            if verdict["result"]!="unsat":
                raise ValueError("Kernel domain obligation unproved")
            if not isinstance(ret,int) or ret not in self.jumpdests or ret>=entry:
                raise ValueError("Unexpected kernel continuation")
            # Exact certificate proves the summarized result and return stack
            # shape for arbitrary canonical a,B. Prefix remains untouched.
            del st.stack[-3:]
            st.stack.append(summary(a,B))
            return ret
    with S.unflattened():
        machine=Composed(code,shared,"independent_composed",limits)
        candidate=machine.run()
        if len(domain_rows)!=12 or sum(o.ok for o in candidate)!=1:
            raise ValueError("Unexpected symbolic success path/kernel call count")
        emit(stage="all_call_domains",proved=len(domain_rows),candidate_paths=len(candidate))
        reference=S.execute(loaded["reference"],shared,"reference",limits)
        if shared.sym_hashes:
            raise ValueError("Unexpected symbolic hashes")
        emit(stage="path_inventory",reference_paths=len(reference),candidate_paths=len(candidate))
        rows=[]
        for i,r in enumerate(reference):
            for j,c in enumerate(candidate):
                mm=V.mismatch(r,c)
                if mm is None:
                    row={"paths":[i,j],"result":"unsat","reason":"identical observable outcome","seconds":0}
                else:
                    row={"paths":[i,j],**decide(shared.axioms()+list(r.path)+list(c.path)+[mm],timeout=10000,rlimit=10000000)}
                rows.append(row)
                emit(stage="composed_path_pair",**row)
    passed=bool(rows) and all(r["result"]=="unsat" for r in rows)
    emit(stage="final",bytecode_sha256=EXPECTED,domains_proved=len(domain_rows),
         path_pairs=len(rows),outcomes=dict(Counter(r["result"] for r in rows)),
         independent_whole_program_equivalence="proved" if passed else "not_proved",
         scope="staticcall_observable_equivalence_not_gas_or_official_acceptance")
    if not passed:
        raise SystemExit(1)

def stock_gas():
    # Use actual stock symbolic execution for gas, not the summarized machine.
    # Preserve full stock corpus and concrete witness replay requirements.
    code,loaded=rebuild()
    limits=V.target_limits(loaded["target"])
    shared=S.Shared(S.Calldata())
    ref=S.execute(loaded["reference"],shared,"reference",limits)
    cand=S.execute(code,shared,"candidate",limits)
    if shared.sym_hashes:
        raise ValueError("Unexpected symbolic hashes in gas exploration")
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        V.corpus_precheck(loaded["reference"],code,loaded["valid"]+loaded["behavior"],anvil,limits)
        rw=V.worst_case_gas(loaded["reference"],ref,shared.axioms(),shared,"reference",anvil,limits)
        cw=V.worst_case_gas(code,cand,shared.axioms(),shared,"candidate",anvil,limits)
        rc,cc=V.measure_gas(loaded,code,anvil)
        if rw["gas"]!=loaded["target"]["baseline_value"] or rw["revm_gas"]!=rw["gas"] or cw["revm_gas"]!=cw["gas"] or rc>rw["gas"] or cc>cw["gas"]:
            raise ValueError("Stock gas witness obligations failed")
    emit(stage="independent_stock_gas",reference_worst_gas=rw["gas"],candidate_worst_gas=cw["gas"],reference_corpus_gas=rc,candidate_corpus_gas=cc,reference_witness_sha256=hashlib.sha256(bytes.fromhex(rw["witness_calldata"])).hexdigest(),candidate_witness_sha256=hashlib.sha256(bytes.fromhex(cw["witness_calldata"])).hexdigest(),official_acceptance=False)
    emit(stage="research_complete",official_acceptance=False,submission_ready=False)

if __name__=="__main__":
    main()
    stock_gas()

