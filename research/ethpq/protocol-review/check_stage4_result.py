"""Verify the archived Stage 4 research candidate independently of the benchmark harness."""
import hashlib
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "falcon-80"))
from audit_stage3 import check

def verify():
    ledger = json.loads((root / "FALCON-RESEARCH-RESULTS-20261214.json").read_text())
    row = next(x for x in ledger["rows"] if x["variant"] == "stride_cycle")
    code = bytes.fromhex((root / "stage4-runtime.hex").read_text())
    assert hashlib.sha256(code).hexdigest() == row["runtime_sha256"]
    source = (root / row["source"]).read_bytes()
    assert hashlib.sha256(source).hexdigest() == row["source_sha256"]
    assert len(code) == row["bytes"] <= 989
    gas = check(code)
    assert gas == row["witnessed_gas"] == row["independent_revm_gas"] < 17195
    print("SHA-256 checks and 265 local cases passed")

if __name__ == "__main__":
    verify()
