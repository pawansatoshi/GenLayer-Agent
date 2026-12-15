"""Offline review gate. Never closes, opens, signs or submits a PR."""
from hashlib import sha256
import json
from pathlib import Path
import sys

TARGET = 'ethfalcon-normalize512-evm'
REFERENCE = '99c5dfc041b2722d803f5b09a537da8b41e31314556b12ce9bc8b03cded1593c'


def assess(artifact, proof, replay, best):
    raw = bytes.fromhex(artifact['bytecode'][2:])
    digest = sha256(raw).hexdigest()
    src = sha256(artifact['source'].encode()).hexdigest()
    gas = proof['metric_value']
    report = proof['report']
    witness = report['candidate_worst_case']
    checks = {
        'target': proof['target'] == artifact['target'] == TARGET,
        'reference': proof['reference_hash'] == REFERENCE,
        'metric': proof['metric'] == 'exec_gas' and proof['checker'] == 'evm-equivalence-v1',
        'size': 0 < len(raw) == replay['size'] <= 989,
        'runtime': proof['bytecode_sha256'] == replay['runtime_sha256'] == digest,
        'source': report['source']['source_sha256'] == replay['source_sha256'] == src,
        'coverage': replay['cases'] == [20,37,143],
        'gas': gas == witness['gas'] == witness['revm_gas'] == replay['gas'] == replay['replay'],
        'qualification': 4000 <= gas <= best-3000,
    }
    return [key for key, passed in checks.items() if not passed]


def main():
    from ratchet import evm_miter as V, evm_gas
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent/'falcon-stock-proof'))
    from replay import replay
    path = Path(sys.argv[1])
    best = int(sys.argv[2])
    data = path.read_bytes()
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        proof = V.verify_bytes(data, anvil)
        measurements = replay(path, anvil)
    failed = assess(json.loads(data), proof, measurements, best)
    print(json.dumps(dict(failed=failed, measurements=measurements, cutoff=best-3000)))
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
