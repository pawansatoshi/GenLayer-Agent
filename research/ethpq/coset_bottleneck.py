"""Build the r4-bottom artifact or inspect its official success-path terms.

Run inside the pinned checker container with its unmodified ratchet package.
The profiling mode describes the formula. It does not issue a proof verdict.
"""

import argparse
import hashlib
import json
import time
from pathlib import Path

import z3
from ratchet import bitblast_sat as bitblast
from ratchet import evm_miter as verifier
from ratchet import symbolic_evm as symbolic

TARGET = "leanpcs-gf128-mulfield-coset8-evm"
SCAFFOLD = "743ffbfb0589e4182625d4a95d8ec6323f52285b2fd8d414fd0d2a53244dc1a2"
KERNEL = "8e28389ce48a5d90be354a0b75c7e0163933e6a01989c5f1ff4094bd0cc253c3"


def rebuild(scaffold, kernel):
    raw = scaffold.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SCAFFOLD:
        raise ValueError("Scaffold differs from the pinned PR 116 artifact")
    kernel_source = kernel.read_bytes()
    if hashlib.sha256(kernel_source).hexdigest() != KERNEL:
        raise ValueError("Kernel differs from the measured r4-bottom source")
    artifact = json.loads(raw)
    prefix, body = artifact["source"].split("function pcl(a, B) -> acc {", 1)
    _, suffix = body.split("}", 1)
    source = prefix + kernel_source.decode("utf-8") + suffix
    code = verifier.compile_source(source, artifact["compiler"])
    if artifact["target"] != TARGET or len(code) != 1824:
        raise ValueError("The input does not reproduce the r4-bottom target and byte length")
    return {**artifact, "source": source, "bytecode": "0x" + code.hex()}, code


def counts(formulas):
    seen = set()
    products = 0
    remaining = list(formulas)
    while remaining:
        node = remaining.pop()
        identity = node.get_id()
        if identity in seen:
            continue
        seen.add(identity)
        children = node.children()
        if node.decl().kind() == z3.Z3_OP_BMUL and all(not z3.is_bv_value(child) for child in children):
            products += 1
        remaining.extend(children)
    return {"dag_nodes": len(seen), "nonconstant_products": products}


def model_paths(code):
    loaded = verifier.load_target(TARGET)
    limits = verifier.target_limits(loaded["target"])
    shared = symbolic.Shared(symbolic.Calldata())
    reference = symbolic.execute(loaded["reference"], shared, "reference", limits)
    candidate = symbolic.execute(code, shared, "candidate", limits)
    return shared, reference, candidate


def profile(code):
    shared, reference, candidate = model_paths(code)
    pairs = []
    for original in reference:
        for replacement in candidate:
            if not (original.ok and replacement.ok):
                continue
            slices = verifier._bit_groups(original, replacement, 64)
            terms = [term for group in slices for term in group]
            rewritten, replacements = bitblast.mul_rewrite(terms)
            pairs.append({"return_length": len(original.ret), "return_slices": len(slices),
                          "before": counts(terms), "after": counts(rewritten),
                          "sparse_constant_rewrites": replacements,
                          "recognized_by_bitblaster": bitblast.blastable(rewritten),
                          "reference_stack_returns": len(symbolic.chunk_terms(original.ret)),
                          "candidate_stack_returns": len(symbolic.chunk_terms(replacement.ret))})
    return {"candidate_bytes": len(code), "reference_paths": len(reference), "candidate_paths": len(candidate),
            "symbolic_hashes": len(shared.sym_hashes), "success_pairs": pairs}


def check_slices(code, width):
    """Diagnostic on success paths with every original path condition."""
    shared, reference, candidate = model_paths(code)
    rows = []
    for i, original in enumerate(reference):
        for j, replacement in enumerate(candidate):
            if not (original.ok and replacement.ok):
                continue
            constraints = shared.axioms() + list(original.path) + list(replacement.path)
            for index, group in enumerate(verifier._bit_groups(original, replacement, width)):
                solver = z3.SolverFor("QF_BV")
                solver.set("timeout", 8000)
                solver.set("rlimit", 5_000_000)
                solver.add(*constraints, *group)
                started = time.monotonic()
                result = solver.check()
                rows.append({"paths": [i, j], "slice": index, "result": str(result),
                             "reason": solver.reason_unknown() if result == z3.unknown else None,
                             "seconds": round(time.monotonic() - started, 3)})
    return {"scope": "diagnostic_success_paths_only", "slice_bits": width, "slices": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scaffold", type=Path)
    parser.add_argument("kernel", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--profile", action="store_true")
    mode.add_argument("--slice-bits", type=int, choices=(8, 64))
    args = parser.parse_args()
    artifact, code = rebuild(args.scaffold, args.kernel)
    if args.profile:
        artifact = profile(code)
    elif args.slice_bits:
        artifact = check_slices(code, args.slice_bits)
    print(json.dumps(artifact, sort_keys=True))


if __name__ == "__main__":
    main()
