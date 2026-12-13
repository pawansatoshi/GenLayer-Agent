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


def build(name):
    target, digest = FIXTURES[name]
    if name in ("gf", "fal"):
        a = json.loads(Path(f"/input/{name}-artifacts.json").read_bytes())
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


def gas(cfg, code, limits):
    shared = S.Shared(S.Calldata())
    ref = cfg["reference"]
    paths = [S.execute(b, shared, label, limits) for b, label in
             ((ref, "reference"), (code, "candidate"))]
    need(not shared.sym_hashes, "symbolic hashes")
    emit("stock_paths", path_counts=[len(x) for x in paths],
         path_steps=[[o.steps for o in x] for x in paths])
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
