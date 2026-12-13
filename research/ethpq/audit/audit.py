"""Build, prove independently, and measure unmodified stock gas in isolation."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import time

import z3
from ratchet import evm_gas, evm_miter as V, symbolic_evm as S
import composition
from controls import controls
import falcon
from kernel import need
from vectors import GF, FAL, differential

# These are reproducibility checks on fixtures. No digest is consulted by
# the proof rules. Each fixture must pass every proof and measurement anew.
FIXTURES = {
    "gf": (GF, "8c50b8d36f30bd7d0ad1abff5917545d3e5e689e983a61aed01e216d308c757a"),
    "paired": (GF, "27d86d57cefc9de19a9c8b517d11e463ae965113eb023dd832be2e65e7210128"),
    "control": (GF, "e53e424aecbfa0c940ee53a4cb5314cf650fc7457748e34b97c3e2c3015d45bb"),
    "fal": (FAL, "847d3ffd86ed75d97e296ae9e07f98e3f611011be45c1f78236214d215c6c51b"),
    "diagonals": (FAL, "b7a4c50d224a30eeef5d3a55336e3acb2f65efca65f0594fcdacaa96bb3090d0"),
}
COMPILER = dict(language="Yul", optimize=False, optimize_runs=200, via_ir=False)
START = time.monotonic()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def emit(stage, **row):
    print(json.dumps(dict(stage=stage, seconds=round(time.monotonic()-START, 3),
                          peak_python_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          official_acceptance=False, **row), sort_keys=True), flush=True)


def shift_control(source):
    # Same ABI, tower and packed reduction. Change ONLY the convolution.
    prefix = source.split("    // For each residue")[0].replace(
        "Sparse Karatsuba kernel from our PR #522.", "Shift-and-select control for PR #522.")
    start = """    // Exact shift-and-select control. One sign mask for each bit of a.
    function pcl(a, B) -> acc {
      let b := shr(64,B)
"""
    rows = [f"      acc := xor(acc, and(sar(255,shl({255-i},a)),shl({i},b)))" for i in range(64)]
    return prefix + start + "\n".join(rows) + "\n    }\n  }\n}\n"


def build(name):
    target, digest = FIXTURES[name]
    if name in ("gf", "fal"):
        a = json.loads(Path(f"/input/{name}-artifacts.json").read_bytes())
    else:
        if name == "control":
            src = shift_control(Path(__file__).with_name("paired.yul").read_text())
        else:
            src = Path(__file__).with_name(name+".yul").read_text()
        code = V.compile_source(src, COMPILER)
        a = dict(format=V.FORMAT, target=target, source=src, compiler=COMPILER, bytecode="0x"+code.hex())
    t, code = V.parse_artifact(a)
    need(t == target and digest == sha(code) and a["compiler"] == COMPILER, "fixture identity")
    cfg = V.load_target(target)
    V.check_codesize(cfg["target"], code, "Candidate")
    report = V.check_source(cfg["target"], a, code)
    return a, cfg, code, report


def guards(paths, calldata, target):
    """Prove exact success and failure sets on the unsummarized stock paths."""
    def field(offset, width):
        return z3.Concat(*[calldata.var(i) for i in range(offset, offset+width)])

    # These raw variables are unconstrained on short inputs. The length guard
    # makes their value irrelevant there, exactly as for the padded selector.
    if target == GF:
        abi = z3.And(z3.UGE(calldata.size32, 388), field(0, 4) == 0xebfa1a74)
        domain = [field(i, 16) == 0 for i in range(4, 388, 32)]
    else:
        need(target == FAL, "unknown target")
        abi = z3.And(z3.UGE(calldata.size32, 3076), field(0, 4) == 0x254db0af)
        domain = [z3.ULT(field(i, 2), 12289) for base in (4, 2052)
                  for i in range(base, base+1024, 2)]
    success = z3.And(abi, *domain)
    checks = []
    for name, program in zip(("reference", "candidate"), paths):
        coverage = composition.formula_coverage
        accept = coverage([o for o in program if o.ok])
        reject = coverage([o for o in program if not o.ok])
        for label, bad in [("uncovered", z3.Not(coverage(program))),
                           ("wrong success set", success != accept),
                           ("reverted canonical input", z3.And(success, reject))]:
            checks.append(composition.refute([bad], name+" "+label))
    return checks


def gas(cfg, code, limits):
    shared = S.Shared(S.Calldata())
    ref = cfg["reference"]
    paths = [S.execute(b, shared, label, limits) for b, label in
             ((ref, "reference"), (code, "candidate"))]
    need(not shared.sym_hashes, "symbolic hashes")
    emit("stock_paths", path_counts=[len(x) for x in paths],
         path_steps=[[o.steps for o in x] for x in paths])
    emit("stock_path_guard_audit", checks=guards(paths, shared.calldata, cfg["target"]["id"]))
    vectors = cfg["valid"]+cfg["behavior"]
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        V.corpus_precheck(ref, code, vectors, anvil, limits)
        witnesses = {}
        for b, outcomes, label in zip([ref, code], paths, ["reference", "candidate"]):
            w = V.worst_case_gas(b, outcomes, shared.axioms(), shared, label, anvil, limits)
            need(w["gas"] == w["revm_gas"], "revm witness")
            w["witness_sha256"] = sha(bytes.fromhex(w["witness_calldata"]))
            witnesses[label] = w
        r, c = V.measure_gas(cfg, code, anvil)
        need(r <= witnesses["reference"]["gas"] == cfg["target"]["baseline_value"],
             "reference baseline")
        need(c <= witnesses["candidate"]["gas"], "candidate corpus gas")
        return dict(witnesses=witnesses, corpus=len(vectors), reference_corpus=r,
                    candidate_corpus=c, anvil=anvil.version)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name", choices=FIXTURES)
    p.add_argument("--export", action="store_true", help="write only the compiled artifact to stdout")
    args = p.parse_args()
    need(__debug__ and z3.get_version_string() == "5.5.0", "wrong Python or Z3 flags")
    a, cfg, code, source = build(args.name)
    if args.export:
        print(json.dumps(a, sort_keys=True))
        return
    limits = V.target_limits(cfg["target"])
    emit("rebuild", fixture=args.name, source=source, runtime_bytes=len(code), runtime_sha256=sha(code),
         reference_sha256=sha(cfg["reference"]), ratchet_config=V.ratchet_config(a["target"]),
         z3=z3.get_version_string())
    new = args.name in ("paired", "diagonals")
    emit("controls", rejected=controls(a, code, new, limits))
    emit("differential", outcomes=differential(code, limits, a["target"]))
    if a["target"] == GF:
        result = composition.prove(code, cfg)
        need(len(result["pairs"]) == 15 and len(result["domain_checks"]) == 12, "path regression")
        emit("independent_gf", **result)
    else:
        emit("independent_falcon", **falcon.bridge(), **falcon.link(code, new))
    evidence = gas(cfg, code, limits)
    if a["target"] == GF:
        need(result["summary_gas"] == [evidence["witnesses"]["candidate"]["gas"]], "summary cost")
    emit("stock_gas", **evidence)
    emit("complete", fixture=args.name, independent_only=True, submission_ready=False)


if __name__ == "__main__":
    main()
