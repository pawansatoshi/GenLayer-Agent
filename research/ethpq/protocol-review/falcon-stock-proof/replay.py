"""Independent local gas and regression check. No equivalence verdict."""
from pathlib import Path
import json, sys
from ratchet import evm_miter as V, evm_gas, symbolic_evm as S
from benchmark import check_cases, sha, need
from review import shared, mixed, falcon
import vectors


def replay(path, anvil):
    a = json.loads(path.read_bytes())
    name, code = V.parse_artifact(a)
    cfg = V.load_target(name)
    limits = V.target_limits(cfg["target"])
    V.check_codesize(cfg["target"], code, "Candidate")
    V.check_source(cfg["target"], a, code)
    public = cfg["valid"] + cfg["behavior"]
    V.corpus_precheck(cfg["reference"], code, public, anvil, limits)
    common = shared() + list(mixed())
    previous = list(vectors.fal_cases())
    need([len(public),len(common),len(previous)] == [20,37,143], "case count")
    need(all(falcon(d)==e for d,e in previous), "baseline drift")
    check_cases(code, common + [d for d,_ in previous], limits, anvil)
    ctx = S.Shared(S.Calldata())
    paths = S.execute(code, ctx, "candidate", limits)
    w = V.worst_case_gas(code, paths, ctx.axioms(), ctx, "candidate", anvil, limits)
    data = bytes.fromhex(w["witness_calldata"])
    need(check_cases(code, [data], limits, anvil)==w["gas"]==w["revm_gas"], "gas")
    return dict(file=path.name, source_sha256=sha(a["source"].encode()), runtime_sha256=sha(code),
                size=len(code), gas=w["gas"], replay=w["revm_gas"], witness_sha256=sha(data),
                cases=[len(public),len(common),len(previous)])


if __name__ == "__main__":
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        for filename in sys.argv[1:]:
            print(json.dumps(replay(Path(filename), anvil)), flush=True)
