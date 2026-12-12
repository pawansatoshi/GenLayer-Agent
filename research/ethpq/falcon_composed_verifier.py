"""Reproducible independent composition for the exact submitted Falcon runtime.

The proof is restricted to the reviewed reference/candidate hashes and the
official calldata domain. It is not an enrolled checker or an official verdict.
No modification to the original checker, no signature, no reward claim.
"""
import hashlib,json,sys
from pathlib import Path
from ratchet import symbolic_evm as S,evm_miter as V,evm_gas
import falcon_sparse_composition as C
import falcon_all_length_bridge as R

def require(condition,message):
    if not condition:raise ValueError(message)

def main(path):
    artifact=json.loads(Path(path).read_text())
    target,code=V.parse_artifact(artifact)
    require(target=="ethfalcon-normalize512-evm","unexpected target")
    require(hashlib.sha256(code).hexdigest()==C.HASH,"candidate hash mismatch")
    loaded=V.load_target(target)
    require(hashlib.sha256(loaded["reference"]).hexdigest()==R.REF_HASH,"reference hash mismatch")
    limits=V.target_limits(loaded["target"])
    V.check_codesize(loaded["target"],code,"Candidate")
    V.check_source(loaded["target"],artifact,code)
    # The two independently reviewed expression DAG linkages and arithmetic
    # obligations must be freshly executed, not inferred from previous CI.
    R.main()
    C.lemmas()
    d=C.DAG()
    actual,steps=C.execute(code,d)
    require(actual==C.expected(d),"candidate expression linkage failed")
    C.emit(stage="candidate_link",candidate_paths=len(actual),symbolic_steps=steps,dag_nodes=len(d.nodes),sha256=C.HASH)
    # The candidate's only data-consuming path requires full ABI length.
    # Under that guard all 96 words are actual disjoint calldata slices.
    # For short inputs the guard rejects independently of the padded selector.
    # Reference partitions the same domain, with zero callvalue.
    # The reference bridge proves range, modular difference, centering,
    # sparse diagonal isolation and norm/invalid-input return composition.
    # No equivalence result is attributed to the stock monolithic solver.
    C.emit(stage="composed_linkage",candidate_model_linked=True,reference_model_linked=True,
           scalar_and_integer_obligations_passed=True,callvalue=0,max_calldata_length=(1<<32)-1,
           official_equivalence=False,official_acceptance=False)
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        V.corpus_precheck(loaded["reference"],code,loaded["valid"]+loaded["behavior"],anvil,limits)
        shared=S.Shared(S.Calldata())
        ref=S.execute(loaded["reference"],shared,"reference",limits)
        cand=S.execute(code,shared,"candidate",limits)
        axioms=shared.axioms()
        require(not shared.sym_hashes,"unexpected symbolic hashes")
        C.emit(stage="stock_gas_paths",reference_paths=len(ref),candidate_paths=len(cand))
        ref_gas=V.worst_case_gas(loaded["reference"],ref,axioms,shared,"reference",anvil,limits)
        cand_gas=V.worst_case_gas(code,cand,axioms,shared,"candidate",anvil,limits)
        ref_corpus,cand_corpus=V.measure_gas(loaded,code,anvil)
        require(ref_gas["gas"]==ref_gas["revm_gas"]==loaded["target"]["baseline_value"],"reference gas mismatch")
        require(cand_gas["gas"]==cand_gas["revm_gas"] and cand_corpus<=cand_gas["gas"] and ref_corpus<=ref_gas["gas"],"gas witness mismatch")
        C.emit(stage="final",independent_compositional_evidence=True,stock_worst_case_gas_verified=True,
               reference_gas=ref_gas["gas"],candidate_gas=cand_gas["gas"],corpus_gas=cand_corpus,
               reference_sha256=R.REF_HASH,candidate_sha256=C.HASH,
               official_equivalence=False,official_acceptance=False,submission_ready=False)
if __name__=="__main__":main(sys.argv[1])
