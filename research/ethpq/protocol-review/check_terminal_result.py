"""Repeat the local runtime checks using only the archived research files."""
from pathlib import Path
from hashlib import sha256
import json
from check_stage4_boundaries import verify
from audit_stage3 import check

root=Path(__file__).resolve().parent
ledger=json.loads((root/'FALCON-RESEARCH-RESULTS-20261214.json').read_text())
code=bytes.fromhex((root/'terminal-runtime.hex').read_text())
row=next(x for x in ledger['rows'] if x.get('runtime_sha256')==sha256(code).hexdigest())
assert sha256((root/row['source']).read_bytes()).hexdigest()==row['source_sha256']
assert len(code)==row['bytes']<=989
assert check(code)==row['witnessed_gas']==row['independent_revm_gas']<16268
verify(code)
