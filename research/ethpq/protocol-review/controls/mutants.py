"""End-to-end negative controls on freshly compiled Yul, outside the trusted checker."""
import hashlib
import json
from pathlib import Path
import resource
import time

import z3
from ratchet import evm_miter as V, symbolic_evm as S
from ratchet import partition_gf128 as G, partition_falcon_sparse as F


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def gf_input(first):
    words = [1, 0, 0, 0, 0, 0, 0, 0, first, 1, 1, 1]
    return bytes.fromhex("ebfa1a74") + b"".join(x.to_bytes(32, "big") for x in words)


def fal_input(*b, h=0):
    # Put the first b coefficient at lane 14 (the singleton projection).
    middle = sum(x << (16*((14+i) % 16)) for i, x in enumerate(b))
    return (bytes.fromhex("254db0af") + bytes(1024) + middle.to_bytes(32, "big")
            + bytes(992) + h.to_bytes(32, "big") + bytes(992))


def mutations(gf):
    if gf:
        yield "lost row", "and(a,8)", "and(a,4)", gf_input(8)
        yield "radix saturation", "and(a,0x1111111111111110)", "and(a,0x1111111111111111)", gf_input(1)
        yield "lost claim word", "return(0,64)", "return(0,32)", gf_input(1)
        return
    # Equality decomposition also used by eser07 in pnp.fun#280.
    yield "strict boundary", "34034726", "34034725", fal_input(5833, 89, 54)
    yield "extra unit", "34034726", "34034727", fal_input(5833, 89, 54, 1)
    yield "bad s2 accepted", "iszero(badS2)", "1", fal_input(32768)
    yield "missing h guard", "or(bad(s),bad(h))", "bad(s)", fal_input(h=12289)
    yield "lost column", "0x0000000100000001", "0x0000000000000001", fal_input(6144)
    yield "trailing bytes rejected", "lt(calldatasize(),3076)", "xor(calldatasize(),3076)", fal_input()+b"x"


def run(gf):
    name = "paired" if gf else "diagonals"
    source = Path("/input/"+name+".yul").read_text()
    spec = json.loads(Path("/input/"+name+".json").read_bytes())[0]
    target = spec["ratchet_config"]["id"]
    cfg = V.load_target(target)
    ref = cfg["reference"]
    limits = V.target_limits(cfg["target"])
    require(sha(source.encode()) == spec["source"]["source_sha256"], "wrong source")
    require(sha(ref) == spec["reference_sha256"], "wrong reference")
    compiler = dict(language="Yul", optimize=False, optimize_runs=200, via_ir=False)
    if not gf:
        shared = S.Shared(S.Calldata())
        reference = S.execute(ref, shared, "reference", limits)
    for label, before, after, data in mutations(gf):
        start = time.monotonic()
        require(source.count(before) == 1, label)
        src = source.replace(before, after)
        code = V.compile_source(src, compiler)
        require(sha(code) != spec["runtime_sha256"], "dead mutation")
        V.check_source(cfg["target"], dict(source=src, compiler=compiler), code)
        observed = []
        for runtime in (ref, code):
            ok, raw, _, _ = S.run_concrete(runtime, data, limits)
            observed.append(raw.hex() if ok else "revert")
        require(observed[0] != observed[1], "missing concrete discrepancy for "+label)
        if gf:
            verdict = G.prove_bilinear(ref, code, limits)
        else:
            cand = S.execute(code, shared, label, limits)
            require(not shared.sym_hashes, "unexpected hashes")
            verdict = F.prove_sparse_norm(reference, cand, shared.calldata)
        require(verdict is False, "rule accepted "+label)
        print(json.dumps(dict(case=label, fixture=name, runtime_sha256=sha(code), bytes=len(code),
                              calldata_sha256=sha(data), reference=observed[0], mutant=observed[1],
                              declined=True, wall_s=round(time.monotonic()-start, 3),
                              peak_python_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                              z3=z3.get_version_string()), sort_keys=True))


if __name__ == "__main__":
    run(True)
    run(False)
