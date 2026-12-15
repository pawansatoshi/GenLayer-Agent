"""Read-only concrete cross-checks for PR 28. No proof or verifier hooks."""
import hashlib
import json
from pathlib import Path
from struct import unpack
from collections import Counter
import unittest

from ratchet import evm_gas, evm_miter as evm, symbolic_evm
from test_falcon_boundary_corpus import FalconNormalize512BoundaryTest, _pack
import vectors  # Existing Agent 698 differential inputs, never the oracle.

FALCON = 'ethfalcon-normalize512-evm'
GF128 = 'leanpcs-gf128-mulfield-coset8-evm'
Q = 12289
BOUND = 34034726
MASK = 2**64 - 1
FSEL = bytes.fromhex('254db0af')
GSEL = bytes.fromhex('ebfa1a74')
TARGETS = {
    FALCON: ('diagonals', 10000, 893,
             'ee5bf43e8be8b0cb35d748a9b9d5fe4d48fdf477afb30b81e9d52209a3d945ef',
             'b7a4c50d224a30eeef5d3a55336e3acb2f65efca65f0594fcdacaa96bb3090d0'),
    GF128: ('paired', 200, 743,
            '57ab60769d92b10ccec9b1f154a64f8f4799da32e6e6489809b58109e5d52a86',
            '27d86d57cefc9de19a9c8b517d11e463ae965113eb023dd832be2e65e7210128'),
}


def require(condition, why):
    if not condition:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rebuild(target):
    name, runs, size, ref_hash, cand_hash = TARGETS[target]
    loaded = evm.load_target(target)
    sol = Path('/trusted/ratchet/targets', target, 'Reference.sol').read_text()
    yul = Path('/research', name + '.yul').read_text()
    ref = evm.compile_source(sol, dict(language='Solidity', optimize=True, optimize_runs=runs, via_ir=False))
    cand = evm.compile_source(yul, dict(language='Yul', optimize=False, optimize_runs=200, via_ir=False))
    require(ref == loaded['reference'] and sha(ref) == ref_hash, 'reference rebuild')
    require(len(cand) == size and sha(cand) == cand_hash, 'candidate rebuild')
    return loaded, (ref, cand)


def word(x):
    return x.to_bytes(32, 'big')


def norm(data):
    # Read adjacent big-endian pairs. Reversing all 16 lanes of each word
    # together preserves aligned subtraction and the sum.
    if len(data) < 3076 or data[:4] != FSEL:
        return None
    s, b, h = (unpack('>512H', data[i:i+1024]) for i in (4, 1028, 2052))
    if max(s + h) >= Q:
        return None
    if max(b) >= Q:
        return 'invalid_s2'
    # Distance to nearest multiple of q. No modular addition or packed flags.
    def energy(d):
        return min(abs(d), Q - abs(d)) ** 2
    return sum(map(energy, b)) + sum(energy(u-v) for u, v in zip(s, h))


def falcon(data):
    value = norm(data)
    return None if value is None else word(int(value != 'invalid_s2' and value <= BOUND))


def times_y(x):
    return ((x << 1) & MASK) ^ (0x1b if x >> 63 else 0)


def multiply(a, b):
    # Horner evaluation in the tower. The second basis starts at X*a,
    # with X^2 = 1 + YX. No carry-less product or packed reduction code.
    lo, hi = a & MASK, a >> 64
    xlo, xhi = hi, lo ^ times_y(hi)
    u = v = 0
    for i in reversed(range(64)):
        u, v = times_y(u), times_y(v)
        if b & (1 << i):
            u, v = u ^ lo, v ^ hi
        if b & (1 << (64+i)):
            u, v = u ^ xlo, v ^ xhi
    return u | (v << 64)


def gf128(data):
    if len(data) < 388 or data[:4] != GSEL:
        return None
    words = [int.from_bytes(data[i:i+32], 'big') for i in range(4, 388, 32)]
    if max(words) >= 2**128:
        return None
    # Expanded fold. Input i receives a challenge factor at every zero bit of i.
    result = parity = 0
    for i, value in enumerate(words[:8]):
        parity ^= value
        for bit in (2, 1, 0):
            if not i & (1 << bit):
                value = multiply(value, words[8+bit])
        result ^= value
    return word(result) + word(int(parity == words[-1]))


def shared():
    # Collect the published cases without retyping the vectors. Source and
    # equality vector: eser07, MuncleUscles/pnp.fun#280, comment 7679280565.
    cases = []

    class Capture(FalconNormalize512BoundaryTest):
        def _expect(self, s1, s2, hashed, result):
            def encode(lanes):
                return b''.join(v.to_bytes(2, 'big') for start in range(0, 512, 16)
                                for v in reversed(lanes[start:start+16]))
            data = FSEL + encode(s1) + encode(s2) + encode(hashed)
            require(data == FSEL + _pack(s1) + _pack(s2) + _pack(hashed), 'corpus ABI encoding')
            require(falcon(data) == (None if result is None else word(result)), 'published expectation')
            cases.append(data)

    outcome = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromTestCase(Capture).run(outcome)
    require(outcome.wasSuccessful() and outcome.testsRun == 2 and not outcome.skipped, 'corpus collection')
    require(len(cases) == len(set(cases)) == 10, 'published vector count')
    return cases


def mixed():
    # New decompositions with both terms nonzero. Exercise a negative
    # difference and a modular wrap across adjacent limbs and distant words.
    for delta, (a, b, c, d) in enumerate(((4098, 4152, 44, 9),
                                           (4110, 4140, 55, 1),
                                           (4099, 4151, 46, 3)), -1):
        for start in (0, 15, 16, 255, 496, 511):
            data = bytearray(FSEL + bytes(3072))
            for vector, index, value in ((0, start, a+7), (2, start, 7),
                                         (0, start+1, Q-1), (2, start+1, c-1),
                                         (1, start, Q-b), (1, start+17, d)):
                i = 4 + vector*1024 + (index % 512)*2
                data[i:i+2] = value.to_bytes(2, 'big')
            require(norm(data) == BOUND+delta, 'mixed boundary construction')
            yield bytes(data)
    for s, b, h in ((Q, Q, 0), (0, 65535, Q), (Q-1, Q-1, 0),
                    (0, 6144, 6145), (6145, 6145, 0), (Q-1, 0, Q-1)):
        yield FSEL + b''.join(x.to_bytes(2, 'big') * 512 for x in (s, b, h))
    yield FSEL + bytes(3071)
    yield FSEL + bytes(3072) + b'\xff'*37
    yield bytes(3076)


def folds():
    for i in range(8):
        for j in (0, 63, 64, 127):
            row = [0]*8
            row[i] = 1 << j
            challenges = [(1 << 128)-1, (1 << 127) | 3, 1 << 64]
            yield GSEL + b''.join(map(word, row + challenges + [row[i]]))
    for i in range(12):
        row = [0]*12
        row[i] = 1 << (129 + 11*i)
        yield GSEL + b''.join(map(word, row))
    yield GSEL + bytes(383)
    yield GSEL + bytes(383) + b'\x01\xff'
    yield bytes(388)


def square_windows():
    # Independent check of the published layout, in base 2^16 columns.
    # Bound the integer *sum* of all lower columns, including adjacent
    # off-diagonal products with their multiplicities, before truncation.
    groups = ((0, 2, 6), (1, 3, 7), (4, 9, 11), (5, 10, 12), (8, 13, 15), (14,))
    require(sorted(x for g in groups for x in g) == list(range(16)), 'partition')
    worst = 0
    for group in groups:
        offsets = [i - min(group) for i in group]
        columns = Counter(i+j for i in offsets for j in offsets)
        for lane in offsets:
            k = 2*lane
            require(columns[k] == 1 and not columns[k+1] and 16*k+26 <= 256, 'diagonal overlap')
            lower = sum((count * 6144**2) << (16*j) for j, count in columns.items() if j < k)
            require(lower < 1 << (16*k), 'lower carry')
            worst = max(worst, (lower << 32) >> (16*k))
    require(6144**2 < 2**26 and 32*6144**2 < 2**32, 'projection or prefix overflow')
    return dict(diagonals=16, max_lower_fraction_scaled_by_2pow32_floor=worst,
                max_prefix=32*6144**2, max_total=1024*6144**2)


def arithmetic():
    for x in range(65536):
        bad = (x | ((x & 32767) + 20479)) & 32768
        require(bool(bad) == (x >= Q), 'range flag')
    for x in range(Q):
        mask = ((x+26623) >> 15)*32767
        require((x ^ (mask & (x ^ (Q-x)))) == min(x, Q-x), 'centering')
    for diff in range(1-Q, Q):
        biased = 32768 + diff
        corrected = biased + (Q if biased < 32768 else 0)
        require(0 <= corrected < 65536 and (corrected & 32767) == diff % Q, 'difference')
    # Independent scalar comparison with the existing polynomial oracle only.
    for i in range(128):
        for j in range(128):
            a, b = 1 << i, 1 << j
            require(multiply(a, b) == vectors.field(a, b), 'basis product')
    return dict(range_flags=65536, magnitudes=Q, differences=2*Q-1, scalar_basis_pairs=128**2,
                windows=square_windows())


def check_batch(name, cases, oracle, programs, limits, anvil):
    counts = dict(true=0, false=0, revert=0)
    digest = hashlib.sha256()
    for i, data in enumerate(cases):
        expected = oracle(data)
        good = expected is not None
        expected_pair = good, expected or b''
        counts['revert' if not good else 'true' if expected[-1] else 'false'] += 1
        digest.update(word(len(data)) + data + bytes([good]) + (expected or b''))
        for role, code in zip(('reference', 'candidate'), programs, strict=True):
            ok, returned, _, reason = symbolic_evm.run_concrete(code, data, limits)
            require((ok, returned) == expected_pair and reason == ('return' if good else 'revert'),
                    (name, i, role, 'concrete'))
            require(anvil.measure(code, data)[:2] == expected_pair, (name, i, role, 'revm'))
    return dict(cases=len(cases), results=counts, input_oracle_sha256=digest.hexdigest())


def main():
    require(__debug__, 'Python assertions must be enabled')
    report = dict(scope='finite regression and scalar bounds only', official_acceptance=False,
                  engines=['symbolic_evm.run_concrete', 'Anvil/revm'], roles=['reference', 'candidate'],
                  scalar=arithmetic())
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        report['anvil'] = anvil.version
        for target, oracle, previous, new in (
                (FALCON, falcon, vectors.fal_cases, mixed), (GF128, gf128, vectors.gf_cases, folds)):
            loaded, programs = rebuild(target)
            limits = evm.target_limits(loaded['target'])
            rows = list(previous())
            require(len(rows) == (143 if target == FALCON else 161), 'differential count')
            for i, (data, old) in enumerate(rows):
                require(oracle(data) == old, (target, 'differential expectation', i))
            batches = {'extended': list(new())}
            if target == FALCON:
                batches['eser07'] = shared()
            require(len(batches['extended']) == (27 if target == FALCON else 47), 'extended count')
            report[target] = dict(
                runtime_sha256=list(map(sha, programs)), bytes=list(map(len, programs)),
                prior_oracles_matched=len(rows),
                batches={k: check_batch(k, batch, oracle, programs, limits, anvil)
                         for k, batch in batches.items()})
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
