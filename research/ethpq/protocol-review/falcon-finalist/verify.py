"""Build or verify an unsigned, byte-exact research artifact. No network access."""
from hashlib import sha256
from pathlib import Path
import json
import sys

here = Path(__file__).resolve().parent
root = here.parent
ledger = json.loads((root / 'FALCON-RESEARCH-RESULTS-20261214.json').read_text())
row = next(x for x in ledger['rows'] if x['variant'] == 'complement_pair')
source = (root / 'falcon-80/complement-pair.yul').read_bytes()
runtime = bytes.fromhex((root / 'complement_pair-runtime.hex').read_text())
def require(condition, label):
    if not condition:
        raise SystemExit('Mismatch in ' + label)
require(sha256(source).hexdigest() == row['source_sha256'] ==
        '46450d68d7f5000ff3e84faf13adc0d1fa627bb82c539e0148747cef752e5ceb', 'source')
require(sha256(runtime).hexdigest() == row['runtime_sha256'] ==
        '0fe79a3cce4043e8c4c7559edf46f274c2975446809e75a76e9c6ba0513f6229', 'runtime')
require(len(runtime) == row['bytes'] == 945 and row['byte_cap'] == 989, 'size')
require(row['status'] == 'measured' and row['witnessed_gas'] == row['independent_revm_gas'] == 14338, 'replay record')
require(row['source_commit'] == '6fd60426015dbd356acab4b8be29551aa3fd545d', 'revision')
require([row[k] for k in ('public_cases','shared_extended_cases','previous_concrete_cases')] == [20,37,143], 'regressions')
compiler = dict(language='Yul', optimize=False, optimize_runs=200, via_ir=False)
require(compiler == row['compiler'] and ledger['solc_pin']=='0.8.37+commit.f401782d','compiler')
artifact = dict(format='evm-equivalence-v1',target='ethfalcon-normalize512-evm',
                bytecode='0x'+runtime.hex(),source=source.decode(),compiler=compiler)
payload = (json.dumps(artifact,indent=2)+'\n').encode()
path = here/'complement-pair.json'
if sys.argv[1:] == ['--build']:
    path.write_bytes(payload)
require(path.read_bytes() == payload,'packaged artifact')
print('Unsigned artifact SHA-256',sha256(payload).hexdigest())
