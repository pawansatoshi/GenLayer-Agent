"""Compare research-only run.py output against previously archived independent evidence."""
from hashlib import sha256
import json
from pathlib import Path
import resource
import subprocess
import sys
import time


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def main(name):
    rows = {r["stage"]: r for r in json.loads(Path("/input/baseline.json").read_bytes())}
    build = rows["rebuild"]
    require(rows["complete"]["fixture"] == name == build["fixture"], "fixture")
    raw = Path("/input/artifact.json").read_bytes()
    code = bytes.fromhex(json.loads(raw)["bytecode"][2:])
    require(len(code) == build["runtime_bytes"] and sha256(code).hexdigest() == build["runtime_sha256"],
            "runtime differs from audit")
    before = time.monotonic()
    run = subprocess.run([sys.executable, "-I", "-B", "/trusted/ratchet/run.py",
                          "evm-equivalence-v1", "/input/artifact.json"], stdout=subprocess.PIPE)
    seconds = round(time.monotonic()-before, 3)
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    result = json.loads(run.stdout)
    require(run.returncode == 0 and result.get("result") == "pass", result.get("error", "no verdict"))
    expected = build["ratchet_config"]
    for k in ("reference_hash", "baseline_value", "checker", "metric"):
        require(result[k] == expected[k], k)
    require(result["bytecode_sha256"] == build["runtime_sha256"], "runtime")
    require(result["target"] == expected["id"], "target")
    report = result["report"]
    require(report["source"] == build["source"], "rebuild")
    counts = [report[k+"_paths"] for k in ("reference", "candidate")]
    require(counts == rows["stock_paths"]["path_counts"], "path count")
    tactic = "bilinear" if name in ("gf", "paired") else "sparse_norm"
    pairs = report["pairs"]
    require(pairs[tactic] == 1 and pairs["refined"] == 0 and
            sum(pairs.values()) == counts[0]*counts[1], "missing tactic or incomplete path accounting")
    for role in ("reference", "candidate"):
        witness = report[role+"_worst_case"]
        prior = rows["stock_gas"]["witnesses"][role]
        require(witness["successful_paths"] == prior["successful_paths"] == 1, "unexpected success count")
        require(witness["gas"] == witness["revm_gas"] == prior["gas"] == prior["revm_gas"]
                == report[role+"_worst_gas"], role+" gas")
        # The witness need not be unique. Keep a digest in the log and the
        # entire original JSON in the run artifact.
        witness["witness_sha256"] = sha256(bytes.fromhex(witness["witness_calldata"])).hexdigest()
    require(result["metric_value"] == report["candidate_worst_gas"], "score")
    record = dict(fixture=name, patched_checker=result, official_preflight=False,
                  wall_seconds=seconds, peak_child_kib=peak, runtime_bytes=len(code),
                  patch_sha256=sha256(Path("/input/proposal.patch").read_bytes()).hexdigest())
    print(json.dumps(record, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
