"""Reproduce the bit-routing experiment inside the pinned official container."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from bitunpack_bit_routing import check, source
from ratchet import evm_gas, evm_miter

TARGET = "ethdilithium-bitunpack-evm"
CHECKER = "evm-equivalence-v1"


def verify(optimized, target, candidate):
    compiler = {"language": "Yul", "optimize": optimized, "optimize_runs": 200, "via_ir": False}
    code = evm_miter.compile_source(candidate, compiler)
    limits = evm_miter.target_limits(target["target"])
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        evm_miter.corpus_precheck(target["reference"], code, target["valid"] + target["behavior"], anvil, limits)
        reference_gas, gas = evm_miter.measure_gas(target, code, anvil)
    artifact = {"format": CHECKER, "target": TARGET, "source": candidate, "compiler": compiler,
                "bytecode": "0x" + code.hex()}
    with TemporaryDirectory() as directory:
        path = Path(directory) / "artifact.json"
        path.write_text(json.dumps(artifact), encoding="utf-8")
        finished = subprocess.run([sys.executable, "-I", "-B", "/trusted/ratchet/run.py", CHECKER, str(path)],
                                  capture_output=True, text=True, timeout=170)
    verdict = json.loads(finished.stdout)
    digest = hashlib.sha256(code).hexdigest()
    if (finished.returncode or verdict.get("result") != "pass" or verdict.get("metric_value") != gas
            or verdict.get("checker") != CHECKER or verdict.get("bytecode_sha256") != digest):
        raise SystemExit(f"Official checker did not confirm the experiment: {finished.stdout}")
    return {"compiler_optimizer": optimized, "reference_gas": reference_gas, "gas": gas, "bytes": len(code),
            "valid_vectors": len(target["valid"]), "behavior_vectors": len(target["behavior"]),
            "checker": CHECKER, "result": "pass", "reference_hash": verdict["reference_hash"],
            "bytecode_sha256": digest}


if __name__ == "__main__":
    target = evm_miter.load_target(TARGET)
    output = {"target": TARGET, "independent_vectors": check(), "runs": []}
    for optimized in (False, True):
        output["runs"].append(verify(optimized, target, source()))
    print(json.dumps(output, indent=2))
