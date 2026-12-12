"""One-off exact-candidate research check; never submits or signs anything."""
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from ratchet import evm_gas, evm_miter

TARGET = "leanpcs-gf128-mulfield-coset8-evm"
PIN = "d650601451e51ac9cd04687b176544531d5d32d5"
INPUT = Path("/input")
ARTIFACT = Path("/tmp/candidate.json")


def bounded(args, seconds):
    started = time.monotonic()
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, start_new_session=True) as child:
        try:
            out, err = child.communicate(timeout=seconds)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.communicate()
            return {"state": "timed_out", "seconds": round(time.monotonic()-started, 3)}
        result = {"state": "failed", "exit_code": child.returncode,
                  "seconds": round(time.monotonic()-started, 3)}
        if child.returncode == 0:
            try:
                result["result"] = json.loads(out)
                result["state"] = "returned"
            except ValueError:
                result["state"] = "invalid_output"
        else:
            # Only the final bounded public diagnostic, never a success assertion.
            result["error_tail"] = (err or out)[-1000:]
        return result


def main():
    artifact = json.loads((INPUT / "baseline.json").read_text())
    if artifact["target"] != TARGET:
        raise ValueError("Unexpected pinned baseline target")
    before, old = artifact["source"].split("function pcl(a, B) -> acc {", 1)
    _, after = old.split("}", 1)
    source = before + (INPUT / "candidate.yul").read_text() + after
    code = evm_miter.compile_source(source, artifact["compiler"])
    candidate = {**artifact, "source": source, "bytecode": "0x" + code.hex()}
    raw = (json.dumps(candidate, sort_keys=True, separators=(",", ":")) + "\n").encode()
    ARTIFACT.write_bytes(raw)
    digest = hashlib.sha256(code).hexdigest()
    config = evm_miter.load_target(TARGET)
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        ref_gas, gas = evm_miter.measure_gas(config, code, anvil)
    frontier_path = INPUT / "frontier.json"
    frontier = json.loads(frontier_path.read_text()) if frontier_path.exists() else {}
    cutoff = frontier.get("cutoff")
    valid_frontier = (frontier.get("scope") == "latest-final" and frontier.get("target") == TARGET
                      and type(cutoff) is int and cutoff > 0)
    cap = config["target"]["max_codesize"]
    report = {"target": TARGET, "checker_revision": PIN, "candidate_bytecode_sha256": digest,
              "candidate_artifact_sha256": hashlib.sha256(raw).hexdigest(),
              "candidate_gas": gas, "reference_gas": ref_gas, "runtime_bytes": len(code),
              "frontier": frontier, "target_byte_limit": cap,
              "full_proof": "frontier_unavailable", "eligible_at_observed_frontier": False}
    if valid_frontier:
        report["full_proof"] = "screened_out"
        if gas <= cutoff and len(code) <= cap:
            # Exact official launcher, unchanged internal limits and obligations.
            check = bounded([sys.executable, "-B", "-m", "ratchet.run",
                             "evm-equivalence-v1", str(ARTIFACT)], 900)
            report["official_check"] = check
            verdict = check.get("result")
            if (check["state"] == "returned" and isinstance(verdict, dict)
                    and verdict.get("checker") == "evm-equivalence-v1"
                    and verdict.get("target") == TARGET
                    and verdict.get("metric") == "exec_gas"
                    and verdict.get("bytecode_sha256") == digest
                    and type(verdict.get("metric_value")) is int
                    and verdict["metric_value"] > 0):
                report["full_proof"] = "passed"
                report["eligible_at_observed_frontier"] = verdict["metric_value"] <= cutoff
            else:
                report["full_proof"] = ("timed_out" if check["state"] == "timed_out" else "failed")
                # Separate diagnostics only, never substitute for official proof.
                report["diagnostic"] = bounded(
                    [sys.executable, "-B", __file__, "--diagnostic"], 150)
    print(json.dumps(report, sort_keys=True), flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--diagnostic"]:
        from coset_bottleneck import check_slices
        artifact = json.loads(ARTIFACT.read_text())
        code = bytes.fromhex(artifact["bytecode"].removeprefix("0x"))
        report = check_slices(code, 64)
        report["candidate_bytecode_sha256"] = hashlib.sha256(code).hexdigest()
        print(json.dumps(report, sort_keys=True), flush=True)
    elif not sys.argv[1:]:
        main()
    else:
        raise SystemExit("Unexpected arguments")
