"""Read-only diagnostic for the pinned stock GF128 verifier.

Trace only phase boundaries; never replace solver decisions or alter the
checker. Logs are diagnostics, not hosted preflight verdicts.
"""
import hashlib
import inspect
import json
import resource
import sys
import time
from pathlib import Path

from ratchet import evm_miter as V, evm_gas

TARGET = "leanpcs-gf128-mulfield-coset8-evm"
EXPECTED = "8c50b8d36f30bd7d0ad1abff5917545d3e5e689e983a61aed01e216d308c757a"
START = time.monotonic()
MARKERS = {
    "ref = S.execute(": "reference_exploration",
    "cand = S.execute(": "candidate_exploration",
    "mm = mismatch(": "pair_mismatch",
    "if _slices_unsat(": "slice_check",
    "s.check()": "quick_bv",
    "result, model, lifter = _sample(": "sampling",
    "and _sparse_mul_fastpath(": "sparse_fastpath",
    "result, model, lifter = S.decide(": "full_decision",
    "and _bitlevel_pair(": "bit_level_pair",
    "if _bitlevel_unflattened(": "unflattened_fallback",
    "ref_worst = worst_case_gas(": "reference_gas",
    "cand_worst = worst_case_gas(": "candidate_gas",
}


def emit(stage, **fields):
    print(json.dumps({
        "stage": stage, "elapsed_s": round(time.monotonic()-START, 3),
        "maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "official_equivalence": False, **fields,
    }, sort_keys=True), flush=True)


def trace_factory():
    source, first = inspect.getsourcelines(V.prove_equivalent)
    points = {first+i: label for i, line in enumerate(source)
              for needle, label in MARKERS.items() if needle in line}
    if set(points.values()) != set(MARKERS.values()):
        raise RuntimeError("Pinned verifier layout changed; review diagnostic")
    previous = None
    def local(frame, event, arg):
        nonlocal previous
        if event == "line" and frame.f_lineno in points:
            now = time.monotonic()
            loc = frame.f_locals
            fields = {}
            for side, seq in (("r","ref"),("c","cand")):
                obj = loc.get(side)
                if obj is not None:
                    fields[side+"_path"] = next((i for i,x in enumerate(loc.get(seq,[])) if x is obj), None)
                    fields[side+"_reason"] = str(obj.reason)
            if "formulas" in loc:
                fields["formula_count"] = len(loc["formulas"])
            if previous is not None:
                fields["previous_stage"] = previous[0]
                fields["since_previous_s"] = round(now-previous[1],3)
            stage = points[frame.f_lineno]
            emit(stage, **fields)
            previous = (stage, now)
        return local
    def global_trace(frame,event,arg):
        if event == "call" and frame.f_code is V.prove_equivalent.__code__:
            return local
        return None
    return global_trace


def main():
    raw = Path(sys.argv[1]).read_bytes()
    artifact = json.loads(raw)
    code = bytes.fromhex(artifact["bytecode"].removeprefix("0x"))
    if artifact["target"] != TARGET or hashlib.sha256(code).hexdigest() != EXPECTED:
        raise ValueError("Unexpected artifact")
    emit("start", bytecode_sha256=EXPECTED)
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        sys.settrace(trace_factory())
        try:
            report = V.verify_bytes(raw, anvil)
        finally:
            sys.settrace(None)
    emit("local_stock_verifier_completed", metric_value=report["metric_value"])
    print(json.dumps({"local_stock_report":report,"official_equivalence":False},default=str),flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        emit("diagnostic_error", error=type(exc).__name__, message=str(exc))
        raise
