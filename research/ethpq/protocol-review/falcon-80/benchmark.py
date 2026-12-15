"""Read-only performance experiment; finite checks, not an equivalence verdict."""
import hashlib
import json
from pathlib import Path

from ratchet import evm_miter as V, evm_gas, symbolic_evm as S
from review import falcon, mixed, shared
import vectors
from profile_cost import profile

TARGET = "ethfalcon-normalize512-evm"
REFERENCE_HASH = "ee5bf43e8be8b0cb35d748a9b9d5fe4d48fdf477afb30b81e9d52209a3d945ef"
BASE_HASH = "b7a4c50d224a30eeef5d3a55336e3acb2f65efca65f0594fcdacaa96bb3090d0"
BASE_GAS = 34658
GOAL = 3460

def need(flag, why):
    if not flag:
        raise RuntimeError(why)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def emit(**row):
    print(json.dumps(dict(official_acceptance=False, **row), sort_keys=True), flush=True)

def check_cases(code, cases, limits, anvil=None):
    max_gas = 0
    for data in cases:
        expected = falcon(data)
        result = (expected is not None, expected or b"")
        ok, returned, gas, reason = S.run_concrete(code, data, limits)
        need((ok, returned) == result and reason == ("return" if ok else "revert"),
             "scalar/reference mismatch " + sha(data))
        if anvil is not None:
            measured = anvil.measure(code, data)
            need(measured[:2] == result and measured[2] == gas,
                 "independent engine disagreement " + sha(data))
        if ok:
            max_gas = max(max_gas, gas)
    return max_gas

def main():
    cfg = V.load_target(TARGET)
    ref = cfg["reference"]
    limits = V.target_limits(cfg["target"])
    cap = cfg["target"]["max_codesize"]
    need(sha(ref) == REFERENCE_HASH, "reference changed")
    common = shared() + list(mixed())
    previous = list(vectors.fal_cases())
    need(len(common) == 37 and len(previous) == 143, "coverage changed")
    for data, expected in previous:
        need(falcon(data) == expected, "old expected result drift")
    earlier = [data for data, _ in previous]
    report = []
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        check_cases(ref, common, limits, anvil)
        check_cases(ref, earlier, limits)
        for name, filename, opt in [
            ("baseline_unoptimized", "/research/diagonals.yul", False),
            ("baseline_optimized", "/research/diagonals.yul", True),
            ("dot_unoptimized", "/experiment/dot.yul", False),
            ("dot_optimized", "/experiment/dot.yul", True),
            ("paired_layout", "/experiment/paired-layout.yul", False),
            ("paired_layout2", "/experiment/paired-layout2.yul", False),
            ("fused_pair", "/experiment/fused-pair.yul", False),
            ("fused_geometry", "/experiment/fused-geometry.yul", False),
            ("complement_magnitude", "/experiment/complement-magnitude.yul", False),
            ("complement_guard", "/experiment/complement-guard.yul", False),
            ("deferred_guard", "/experiment/deferred-guard.yul", False),
            ("biased_reduction", "/experiment/biased-reduction.yul", False),
            ("wide_column_norm", "/experiment/wide-column-norm.yul", False),
            ("merged_column", "/experiment/merged-column.yul", False),
            ("chunked_column", "/experiment/chunked-column.yul", False),
            ("tree_energy", "/experiment/tree-energy.yul", False),
            ("affine_energy", "/experiment/affine-energy.yul", False),
            ("inline_energy", "/experiment/inline-energy.yul", False),
            ("stream_energy", "/experiment/stream-energy.yul", False),
            ("dual_dot", "/experiment/dual-dot.yul", False),
            ("straight_dot", "/experiment/straight-dot.yul", False),
            ("cyclic_dot", "/experiment/cyclic-dot.yul", False),
            ("local_stream_energy", "/experiment/local-stream-energy.yul", False),
            ("local_straight_dot", "/experiment/local-straight-dot.yul", False),
            ("local_cyclic_dot", "/experiment/local-cyclic-dot.yul", False),
            ("chain", "/experiment/chain.yul", False),
            ("literal", "/experiment/literal.yul", False),
            ("literal_chain", "/experiment/literal-chain.yul", False),
            ("fold_low", "/experiment/fold-low.yul", False),
            ("fold_full", "/experiment/fold-full.yul", False),
            ("fold_mid", "/experiment/fold-mid.yul", False),
            ("fold_dot", "/experiment/fold-dot.yul", False),
            ("fold_low_opt", "/experiment/fold-low.yul", True),
            ("fold_dot_opt", "/experiment/fold-dot.yul", True),
            ("literal_hot", "/experiment/literal.yul", False),
            ("fold_low_hot", "/experiment/fold-low.yul", False),
            ("fold_full_hot", "/experiment/fold-full.yul", False),
            ("fold_low_opt_hot", "/experiment/fold-low.yul", True),
            ("fold_dot_opt_hot", "/experiment/fold-dot.yul", True),
            ("fold_literals", "/experiment/fold-literals.yul", False),
            ("fold_add", "/experiment/fold-add.yul", False),
            ("fold_tight", "/experiment/fold-tight.yul", False),
            ("fold_add_hot", "/experiment/fold-add.yul", False),
            ("fold_tight_hot", "/experiment/fold-tight.yul", False),
            ("stack_pair", "/experiment/stack-pair.yul", False),
            ("stack_cycle", "/experiment/stack-cycle.yul", False),
            ("relative_cycle", "/experiment/relative-cycle.yul", False),
            ("negative_cycle", "/experiment/negative-cycle.yul", False),
            ("double_cycle", "/experiment/double-cycle.yul", False),
            ("fused_cycle", "/experiment/fused-cycle.yul", False),
            ("stride_cycle", "/experiment/stride-cycle.yul", False),
            ("direct_route", "/experiment/direct-route.yul", False),
            ("split_route", "/experiment/split-route.yul", False),
            ("joint_decision", "/experiment/joint-decision.yul", False),
            ("joint_guard", "/experiment/joint-guard.yul", False),
            ("staged_guard", "/experiment/staged-guard.yul", False),
            ("paired_b", "/experiment/paired-b.yul", False),
            ("mirror_product", "/experiment/mirror-product.yul", False),
            ("mirror_sum", "/experiment/mirror-sum.yul", False),
            ("live_frame", "/experiment/live-frame.yul", False),
            ("shared_square", "/experiment/shared-square.yul", False),
            ("twin_square", "/experiment/twin-square.yul", False),
            ("quad_square", "/experiment/quad-square.yul", False),
            ("deferred_square", "/experiment/deferred-square.yul", False),
            ("stacked_moduli", "/experiment/stacked-moduli.yul", False),
            ("compact_frame", "/experiment/compact-frame.yul", False),
            ("complement_pair", "/experiment/complement-pair.yul", False),
        ]:
            source = Path(filename).read_text()
            compiler = dict(language="Yul", optimize=opt,
                            optimize_runs=1_000_000 if name.endswith("_hot") else 200,
                            via_ir=False)
            row = dict(variant=name, compiler=compiler, status="not_verified")
            try:
                code = V.compile_source(source, compiler)
                if name == "baseline_unoptimized":
                    need(sha(code) == BASE_HASH, "historical baseline drift")
                V.check_source(cfg["target"], dict(source=source, compiler=compiler), code)
                row = dict(variant=name, bytes=len(code), runtime_sha256=sha(code),
                           source_sha256=sha(source.encode()),
                           compiler=compiler, byte_cap=cap, byte_cap_met=len(code)<=cap)
                emit(stage="compile", **row)
                if name in ("compact_frame", "complement_pair", "deferred_square", "stacked_moduli", "twin_square", "quad_square", "shared_square", "mirror_product", "mirror_sum", "live_frame", "joint_guard", "staged_guard", "paired_b", "direct_route", "split_route", "joint_decision", "stride_cycle", "double_cycle", "fused_cycle", "stack_pair", "stack_cycle", "relative_cycle", "negative_cycle", "fold_low", "fold_low_hot", "fold_add_hot", "fold_tight_hot"):
                    emit(stage="runtime_record", variant=name, runtime_hex=code.hex())
                sample_max = max(check_cases(code, common, limits, anvil),
                                 check_cases(code, earlier, limits))
                V.corpus_precheck(ref, code, cfg["valid"] + cfg["behavior"], anvil, limits)
                row.update(shared_extended_cases=37, previous_concrete_cases=143,
                           public_cases=len(cfg["valid"] + cfg["behavior"]),
                           sample_max_gas=sample_max)
                emit(stage="regression", **row)
                if len(code) <= cap:
                    # Standard stock worst-case gas measurement, not an equivalence proof.
                    ctx = S.Shared(S.Calldata())
                    paths = S.execute(code, ctx, name, limits)
                    need(not ctx.sym_hashes, "unexpected symbolic hash")
                    w = V.worst_case_gas(code, paths, ctx.axioms(), ctx, name, anvil, limits)
                    need(w["gas"] == w["revm_gas"] and sample_max <= w["gas"], "gas witness")
                    if name == "baseline_unoptimized":
                        need(w["gas"] == BASE_GAS, "historical gas drift")
                    witness = bytes.fromhex(w["witness_calldata"])
                    check_cases(code, [witness], limits, anvil)
                    replay = anvil.measure(code, witness)
                    need(replay[2] == w["gas"], "fresh independent witness replay")
                    row.update(witnessed_gas=w["gas"], independent_revm_gas=replay[2],
                               witness_sha256=sha(bytes.fromhex(w["witness_calldata"])),
                               reduction_pct=round(100*(BASE_GAS-w["gas"])/BASE_GAS, 3),
                               goal_met=w["gas"]<=GOAL)
                else:
                    row.update(witnessed_gas=None, goal_met=False, reason="byte cap exceeded")
                row["status"] = "measured" if row.get("witnessed_gas") is not None else "ineligible"
                if row["status"] == "measured":
                    try:
                        observed = profile(code, bytes.fromhex("254db0af") + bytes(3072), limits, anvil)
                        row["profile"] = observed
                        emit(stage="cost_profile", variant=name, **observed)
                    except Exception as exc:
                        row["profile_error"] = f"{type(exc).__name__}: {exc}"
                        emit(stage="profile_unavailable", variant=name, reason=row["profile_error"])
            except Exception as exc:
                if name == "baseline_unoptimized":
                    raise
                row.update(status="rejected", witnessed_gas=None, goal_met=False,
                           reason=f"{type(exc).__name__}: {exc}")
                emit(stage="variant_rejected", **row)
            report.append(row)
            emit(stage="variant_complete", **row)
    emit(stage="summary", baseline_gas=BASE_GAS, target_gas=GOAL, results=report)
    need(all(row["status"] != "rejected" for row in report),
         "One or more variants rejected; see per-variant results")

if __name__ == "__main__":
    main()
