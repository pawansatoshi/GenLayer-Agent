"""Run the pinned official corpus and a bounded, unmodified equivalence check."""

import json
import subprocess  # nosec B404
import sys
from pathlib import Path

from ratchet import evm_gas, evm_miter  # Provided by the pinned protocol mount.

TARGET = "leanpcs-gf128-mulfield-coset8-evm"


def main():
    inputs = Path("/input")
    artifact = json.loads((inputs / "baseline.json").read_text())
    if artifact["target"] != TARGET:
        raise ValueError("Unexpected reference target")
    before, old = artifact["source"].split("function pcl(a, B) -> acc {", 1)
    _, after = old.split("}", 1)
    source = before + (inputs / "candidate.yul").read_text() + after
    code = evm_miter.compile_source(source, artifact["compiler"])
    config = evm_miter.load_target(TARGET)
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        reference, gas = evm_miter.measure_gas(config, code, anvil)
    byte_limit = config["target"]["max_codesize"]
    frontier_path = inputs / "frontier.json"
    frontier = json.loads(frontier_path.read_text()) if frontier_path.exists() else None
    cutoff = frontier["cutoff"] if frontier and frontier.get("scope") == "latest-final" and frontier.get("target") == TARGET else None
    proof = "screened_out" if cutoff is not None else "frontier_unavailable"
    official_metric = None
    if cutoff is not None and gas <= cutoff and len(code) <= byte_limit:
        # The benchmark container supplies an isolated private tmpfs.
        document = Path("/tmp/candidate.json")  # nosec B108
        document.write_text(json.dumps({**artifact, "source": source, "bytecode": "0x" + code.hex()}))
        try:
            check = subprocess.run([sys.executable, "-B", "-m", "ratchet.run", "evm-equivalence-v1", str(document)],  # nosec B603
                                   check=False, capture_output=True, text=True, timeout=85)
            proof = "failed"
            if check.returncode == 0:
                verdict = json.loads(check.stdout)
                if verdict.get("checker") == "evm-equivalence-v1" and type(verdict.get("metric_value")) is int:
                    proof = "passed"
                    official_metric = verdict["metric_value"]
        except subprocess.TimeoutExpired:
            proof = "timed_out"
    print(json.dumps({"scope": "pinned_official_corpus", "reference_gas": reference, "candidate_gas": gas,
                      "runtime_bytes": len(code), "valid_vectors": len(config["valid"]),
                      "behavior_vectors": len(config["behavior"]), "full_proof": proof,
                      "frontier_gas": frontier["best_gas"] if cutoff is not None else None, "frontier_cutoff": cutoff,
                      "target_byte_limit": byte_limit, "official_worst_case_gas": official_metric}))


if __name__ == "__main__":
    main()
