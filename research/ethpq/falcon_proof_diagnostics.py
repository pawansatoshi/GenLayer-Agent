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
    # The pinned checker is untouched. Periodic Python stacks go to stderr.
    # This instrumented run is diagnostic even if the checker prints PASS.
    child = ("import faulthandler,runpy,sys;"
             "faulthandler.dump_traceback_later(20,repeat=True);"
             "sys.argv=['ratchet.run','evm-equivalence-v1',sys.argv[1]];"
             "runpy.run_module('ratchet.run',run_name='__main__')")
    before = memory()
    emit("proof_start", memory=before)
    start = time.monotonic()
    proc = subprocess.Popen([sys.executable,"-u","-B","-c",child,str(artifact)])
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
    p.add_argument("--prepare", choices=("profile","scalar"))
    p.add_argument("--inspect", action="store_true")
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--request", type=Path)
    args = p.parse_args()
    if args.self_test:
        print(json.dumps({"scalar_identity_cases":scalar_selfcheck()}))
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
