"""Experimental proof of an exact artifact using unconditional diagonal rewrites.

No change to installed ratchet package, submission, or official verdict.
All path pairs remain mandatory; SAT and UNKNOWN never count as proof.
Gas uses original bytecode and stock worst-case witnesses, not rewritten gas.
"""
import hashlib,json,sys,time
from pathlib import Path
from collections import Counter
import z3
from sparse_square_normalizer import inspect
from ratchet import symbolic_evm as S,evm_miter as V,evm_gas

def emit(**row):
    print(json.dumps(dict(official_equivalence=False,official_acceptance=False,**row),sort_keys=True),flush=True)

def rewrite(formulas):
    report,pairs=inspect(formulas)
    if report["truncated"]:
        return formulas,dict(report,applied=0)
    if not pairs:
        return formulas,dict(report,applied=0)
    # Substitution is simultaneous and only uses unconditional identities.
    # Retain every path predicate and observable mismatch formula.
    result=[z3.substitute(f,*pairs) for f in formulas]
    return result,dict(report,applied=len(pairs))

def main(path):
    artifact=json.loads(Path(path).read_text())
    target,code=V.parse_artifact(artifact)
    assert hashlib.sha256(code).hexdigest()=="847d3ffd86ed75d97e296ae9e07f98e3f611011be45c1f78236214d215c6c51b"
    loaded=V.load_target(target)
    limits=V.target_limits(loaded["target"])
    V.check_codesize(loaded["target"],code,"Candidate")
    V.check_source(loaded["target"],artifact,code)
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        V.corpus_precheck(loaded["reference"],code,loaded["valid"]+loaded["behavior"],anvil,limits)
        shared=S.Shared(S.Calldata())
        ref=S.execute(loaded["reference"],shared,"reference",limits)
        cand=S.execute(code,shared,"candidate",limits)
        axioms=shared.axioms()
        assert not shared.sym_hashes,"Experiment limited to no symbolic hashes"
        emit(stage="path_inventory",reference_paths=len(ref),candidate_paths=len(cand))
        results=[]
        for i,r in enumerate(ref):
            for j,c in enumerate(cand):
                mm=V.mismatch(r,c)
                if mm is None:
                    row=dict(paths=[i,j],result="unsat",reason="identical observable outcome",applied=0,seconds=0)
                else:
                    formulas=axioms+list(r.path)+list(c.path)+[mm]
                    t=time.monotonic()
                    rewritten,stats=rewrite(formulas)
                    emit(stage="pair_begin",paths=[i,j],**stats)
                    if V._slices_unsat(list(r.path)+list(c.path),[p[-1] for p in (r.path,c.path) if p],bool(axioms)):
                        verdict=z3.unsat
                    else:
                        verdict,_,_=S.decide(rewritten,V.EQ_BV_RLIMIT,V.EQ_INT_RLIMIT)
                    row=dict(paths=[i,j],result=str(verdict),seconds=round(time.monotonic()-t,3),**stats)
                results.append(row);emit(stage="pair_result",**row)
        counts=dict(Counter(r["result"] for r in results))
        passed=len(results)==len(ref)*len(cand) and all(r["result"]=="unsat" for r in results)
        emit(stage="equivalence",experimental_equivalence=passed,counts=counts,pairs=len(results),rewrites=sum(r["applied"] for r in results))
        if not passed:
            raise SystemExit("Experimental proof incomplete; no verdict claimed")
        ref_gas=V.worst_case_gas(loaded["reference"],ref,axioms,shared,"reference",anvil,limits)
        cand_gas=V.worst_case_gas(code,cand,axioms,shared,"candidate",anvil,limits)
        ref_corpus,cand_corpus=V.measure_gas(loaded,code,anvil)
        assert ref_gas["gas"]==ref_gas["revm_gas"]==loaded["target"]["baseline_value"]
        assert cand_gas["gas"]==cand_gas["revm_gas"] and cand_corpus<=cand_gas["gas"] and ref_corpus<=ref_gas["gas"]
        emit(stage="final",experimental_equivalence=True,experimental_worst_case_verified=True,reference_gas=ref_gas["gas"],candidate_gas=cand_gas["gas"],corpus_gas=cand_corpus,submission_ready=False)
if __name__=="__main__":
    main(sys.argv[1])
