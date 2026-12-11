"""Bounded Falcon diagnostics only. Never produces an eligible submission."""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

Q = 12289
MASK = (1 << 256) - 1
DOT_SOURCE = "eaa67032f396a2dcd4543b246b252ec5b3a39984ab3d9c333990476f74ee342a"
DOT_BYTECODE = "13d0a4f96bc7d4d8e66648c20c868a1fe069ad16ba752465909fdf4a9b2649d2"
TARGET = "ethfalcon-normalize512-evm"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def scalar_source():
    """Reference-order scalar squares; no packed multiplication or s2 guard."""
    from research.ethpq.outcome_falcon import reference_order_source
    src = reference_order_source()
    src = src.replace('object "FalconReferenceOrder"', 'object "FalconScalarSigned"')
    src = src.replace('    invalidS2 := or(invalidS2,bad(b))\n', '')
    for k in range(16):
        v = f"and(shr({16*k},b),65535)" if k else "and(b,65535)"
        old = f"    total := add(total,square({v}))"
        new = f"    {{ let x := {v} invalidS2 := or(invalidS2,gt(x,12288)) total := add(total,square(x)) }}"
        if src.count(old) != 1:
            raise ValueError("Unexpected baseline scalar loop")
        src = src.replace(old, new)
    # Only the middle-array flag changes representation; h/s1 retain the old guard.
    import re
    src, n = re.subn(r"iszero\(and\(invalidS2,0x[0-9a-f]+\)\)", "iszero(invalidS2)", src)
    if n != 1:
        raise ValueError("Unexpected baseline middle-array flag")
    old = "let cond := gt(v,6144) let c := add(mul(cond,sub(12289,v)),mul(sub(1,cond),v)) out := mul(c,c)"
    if src.count(old) != 1:
        raise ValueError("Unexpected baseline centering")
    return src.replace(old, "let c := sub(v,mul(gt(v,6144),12289)) out := mul(c,c)")


def scalar_selfcheck():
    for x in range(65536):
        c = int(x > 6144)
        a = (c * (Q-x) + (1-c)*x) & MASK
        b = (x - c*Q) & MASK
        if (a*a & MASK) != (b*b & MASK) or (x >= Q) != (x > Q-1):
            raise ValueError("Scalar identity mismatch")
    return 65536



def compact_source(mode):
    """New hypotheses: bounded unroll, preserve full ABI and all range checks."""
    from research.ethpq import outcome_falcon as f
    if mode == "scalar4":
        # Preserve reference ADDMOD and per-lane s2 range flag. Factor the
        # sixteen repeated bodies into four groups with four lanes each.
        src = scalar_source()
        first = []
        second = []
        for k in range(16):
            s = f"and(shr({16*k},s),65535)" if k else "and(s,65535)"
            h = f"and(shr({16*k},h),65535)" if k else "and(h,65535)"
            b = f"and(shr({16*k},b),65535)" if k else "and(b,65535)"
            first.append(f"    total := add(total,square(addmod({h},sub(12289,{s}),12289)))")
            second.append(f"    {{ let x := {b} invalidS2 := or(invalidS2,gt(x,12288)) total := add(total,square(x)) }}")
        for lines,advance in ((first,"s := shr(64,s) h := shr(64,h)"),(second,"b := shr(64,b)")):
            old = "\n".join(lines)
            if src.count(old) != 1:
                raise ValueError("Unexpected unrolled baseline")
            new = "    for { let group := 0 } lt(group,4) { group := add(group,1) } {\n" + "\n".join(lines[:4]) + "\n      " + advance + "\n    }"
            src = src.replace(old,new)
        return src.replace("FalconScalarSigned","FalconScalarCompact4")
    if mode == "packed8":
        # Retain already-tested guarded centering, but replace the two
        # wide variable-by-variable products with isolated scalar squares.
        src = f.source("scalar")
        old = "\n".join(f"    {{ let x := and(shr({16*k},v),65535) out := add(out,mul(x,x)) }}" for k in range(16))
        body = "\n".join(f"    {{ let x := and(shr({16*k},v),65535) out := add(out,mul(x,x)) }}" for k in range(8))
        if src.count(old) != 1:
            raise ValueError("Unexpected scalar-square baseline")
        return src.replace(old,"    for { let group := 0 } lt(group,2) { group := add(group,1) } {\n"+body+"\n      v := shr(128,v)\n    }").replace("FalconGuardedNorm","FalconGuardedScalar8")
    raise ValueError("Unknown compact hypothesis")


def compact_selfcheck():
    from research.ethpq import outcome_falcon as f
    import random
    rng = random.Random(698)
    cases = [0, (1 << 256)-1, f.rep(6144), f.rep(12288), f.rep(12289)]
    cases += [rng.getrandbits(256) for _ in range(2048)]
    for w in cases:
        for width in (4,8):
            v = w
            actual = 0
            lanes = []
            for _ in range(16//width):
                group = [(v >> (16*k)) & 65535 for k in range(width)]
                lanes.extend(group)
                actual += sum(x*x for x in group)
                v >>= 16*width
            if lanes != f.lanes(w) or actual != f.scalar(w):
                raise ValueError("Compact schedule mismatch")
    for mode in ("scalar4","packed8"):
        src = compact_source(mode)
        if "0x254db0af" not in src or "lt(group," not in src:
            raise ValueError("Missing compact source invariant")
    return len(cases)*2


def prepare(mode, out):
    from research.ethpq.outcome_jobs import candidate_source
    from scripts.agent698.outcome_worker import read_frontiers, eligible_frontier
    live, _, active, _ = read_frontiers()
    if TARGET not in active or not eligible_frontier(live.get(TARGET), TARGET):
        raise SystemExit("No fresh eligible frontier; diagnostic not run")
    if mode == "profile":
        src, opt = candidate_source("falcon-guarded-reverse-dot-v3")
        if digest(src.encode()) != DOT_SOURCE:
            raise ValueError("Historical candidate hash changed")
        count = None
    elif mode in ("scalar4","packed8"):
        src, opt = compact_source(mode), False
        count = scalar_selfcheck()
        compact_selfcheck()
        if mode == "packed8":
            from research.ethpq.outcome_falcon import check
            check("scalar")
    else:
        src, opt = scalar_source(), True
        count = scalar_selfcheck()
    out.write_text(json.dumps({"mode": mode, "source": src,
        "source_sha256": digest(src.encode()), "cutoff": live[TARGET]["cutoff"],
        "scalar_identity_cases": count, "compiler": {"language":"Yul",
        "optimize":opt,"optimize_runs":200,"via_ir":False}}, sort_keys=True))


def memory():
    result = {}
    for key in ("memory.current", "memory.peak", "memory.events"):
        try:
            raw = (Path("/sys/fs/cgroup") / key).read_text().strip()
            result[key] = int(raw) if key != "memory.events" else {
                k:int(v) for k,v in (line.split() for line in raw.splitlines())}
        except (OSError, ValueError):
            result[key] = None
    return result


def emit(event, **fields):
    print(json.dumps({"diagnostic_only": True, "event": event, **fields}, sort_keys=True), flush=True)


def inspect(request):
    from ratchet import evm_gas, evm_miter
    req = json.loads(request.read_text())
    src = req["source"]
    if digest(src.encode()) != req["source_sha256"]:
        raise ValueError("Input hash mismatch")
    emit("start", mode=req["mode"], source_sha256=req["source_sha256"],
         cutoff=req["cutoff"], scalar_identity_cases=req["scalar_identity_cases"])
    cfg = evm_miter.load_target(TARGET)
    code = evm_miter.compile_source(src, req["compiler"])
    code_hash = digest(code)
    if req["mode"] == "profile" and code_hash != DOT_BYTECODE:
        raise ValueError("Historical bytecode hash changed")
    limits = evm_miter.target_limits(cfg["target"])
    cap = cfg["target"]["max_codesize"]
    emit("compiled", bytecode_sha256=code_hash, runtime_bytes=len(code), byte_limit=cap)
    if len(code) > cap:
        emit("screened_out", reason="bytecode size")
        return
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        evm_miter.corpus_precheck(cfg["reference"], code, cfg["valid"]+cfg["behavior"], anvil, limits)
        ref, gas = evm_miter.measure_gas(cfg, code, anvil)
    emit("screen", reference_gas=ref, candidate_gas=gas,
         corpus_cases=len(cfg["valid"])+len(cfg["behavior"]), cutoff=req["cutoff"])
    if gas > req["cutoff"]:
        emit("screened_out", reason="gas")
        return
    artifact = Path("/tmp/falcon-diagnostic.json")
    artifact.write_text(json.dumps({"format":"evm-equivalence-v1","target":TARGET,
        "source":src,"compiler":req["compiler"],"bytecode":"0x"+code.hex()}))
    # Sample cgroup memory from the parent only. Avoid asynchronous Python
    # stack dumping after the earlier instrumented child crashed with SIGSEGV.
    # The official checker is executed normally and remains unmodified.
    before = memory()
    emit("proof_start", memory=before)
    start = time.monotonic()
    proc = subprocess.Popen([sys.executable,"-u","-B","-m","ratchet.run","evm-equivalence-v1",str(artifact)])
    try:
        while proc.poll() is None:
            elapsed = time.monotonic() - start
            emit("memory_sample", elapsed_seconds=round(elapsed,1), memory=memory())
            if elapsed >= 420:
                proc.kill()
                emit("diagnostic_timeout")
                break
            time.sleep(10)
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        emit("proof_end", exit_code=proc.returncode,
             elapsed_seconds=round(time.monotonic()-start,1), memory=memory())
    # A diagnostic is not a proof-ready artifact and never gets submitted.


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--prepare", choices=("profile","scalar","scalar4","packed8"))
    p.add_argument("--inspect", action="store_true")
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--request", type=Path)
    args = p.parse_args()
    if args.self_test:
        print(json.dumps({"scalar_identity_cases":scalar_selfcheck(),"compact_schedule_cases":compact_selfcheck()}))
        # The source-generation invariants also fail closed on baseline drift.
        src = scalar_source()
        assert src.count("gt(x,12288)") == 16
        assert "iszero(invalidS2)" in src
    elif args.prepare and args.request:
        prepare(args.prepare,args.request)
    elif args.inspect and args.request:
        inspect(args.request)
    else:
        p.error("select --prepare, --inspect or --self-test")


if __name__ == "__main__":
    main()
