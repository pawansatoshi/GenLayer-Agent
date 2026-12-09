"""Bound source-level proof for the paired GF(2^64) coset kernel replacement."""

import argparse
import hashlib
import json
import re
from collections import Counter
from itertools import pairwise
from pathlib import Path

TARGET = 'leanpcs-gf128-mulfield-coset8-evm'
COMPILER = {'language': 'Yul', 'optimize': False, 'optimize_runs': 200, 'via_ir': False}
ACCEPTED = (
    '79ce628e273e92deedcb681ad1d10e1068317c15aef45aefe21046b7368a2171',
    '3cd01e4bdfb72ffca9d34e116ee315e3bb805d1e8db10f235a1fa90e3c215ff4',
)
CANDIDATE = (
    '851ceaf307e7ee107fe463902ebc4a312602bf1a7494a8fdd70527301617322b',
    'bcae52114ea6e85ebaf9e406624f98738bb5b8c5b8a9895a5c99a11ab0be2c9b',
)
CONTEXT = '90146775cb38c228cbc1be7359a14c24cf4d15b1444bdd6d1ef8affb1a9f429c'
PACKED = (*range(64), *range(128, 192))


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def bind(artifact, hashes):
    source = artifact['source']
    bytecode = bytes.fromhex(artifact['bytecode'].removeprefix('0x'))
    actual = (hashlib.sha256(source.encode()).hexdigest(), hashlib.sha256(bytecode).hexdigest())
    require(actual == hashes, 'Artifact source or bytecode digest changed')
    require(artifact['target'] == TARGET and artifact['format'] == 'evm-equivalence-v1'
            and artifact['compiler'] == COMPILER, 'Artifact target or compiler metadata changed')
    prefix, body = source.split('function pcl(a, B) -> acc {', 1)
    kernel, suffix = body.split('}', 1)
    context = re.sub(r'\s+', '', re.sub(r'//[^\n]*', '', prefix + suffix))
    require(hashlib.sha256(context.encode()).hexdigest() == CONTEXT, 'Shared caller context changed')
    return tuple(line.strip() for line in kernel.splitlines() if line.strip())


def monomials(left, right):
    return {(a, b, a + b) for a in left for b in right}


def selected_bits(mask):
    bits = int(mask, 16)
    require(bits.bit_length() <= 256, 'Mask exceeds the EVM word')
    return {bit for bit in range(256) if bits >> bit & 1}


def accepted_polynomial(kernel):
    """The base uses SIGNEXTEND as a selector on each shifted B lane."""
    lines = [f'let b{byte} := shr({57 - 8 * byte}, B)' for byte in range(8)]
    projection = set()
    for shift in range(8):
        operand = f'shl({7 - shift}, a)' if shift < 7 else 'a'
        lines.append(f'let s{shift} := {operand}')
        terms = [f'and(signextend({byte}, s{shift}), b{byte})' for byte in range(8)]
        expression = terms[-1]
        for term in reversed(terms[:-1]):
            expression = f'xor({term}, {expression})'
        if shift:
            expression = f'xor(shr(1, acc), {expression})'
        lines.append(f'acc := {expression}')
        for byte in range(8):
            sign_position = 8 * byte + 7
            a_bit = sign_position - (7 - shift)
            bit_terms = set()
            for b_bit in PACKED:
                shifted = b_bit + 64 - (57 - 8 * byte)
                require(sign_position <= shifted < 256, 'SIGNEXTEND includes unselected low bits')
                bit_terms.add((a_bit, b_bit, shifted - (7 - shift)))
            projection ^= bit_terms
    require(tuple(lines) == kernel, 'Accepted SIGNEXTEND kernel changed')
    return projection


def candidate_polynomial(kernel):
    require(len(kernel) == 17 and kernel[0] == 'let b := shr(64, B)', 'Unexpected candidate structure')
    masks = {}
    for line in kernel[1:9]:
        match = re.fullmatch(r'let (([ab])[0-3]) := and\(\2, (0x[0-9a-f]+)\)', line)
        require(match is not None, 'Unrecognized operand mask')
        name, operand, mask = match.groups()
        layout = range(60) if operand == 'a' else PACKED
        bits = selected_bits(mask)
        require(bits and bits.issubset(layout), 'Multiplicand escapes its lane')
        masks[name] = bits
    require(len(masks) == 8, 'Missing distinct multiplicand masks')
    projection = set()
    greatest_coeff = 0
    for group, line in enumerate(kernel[9:13]):
        factors = re.findall(r'mul\((a[0-3]), (b[0-3])\)', line)
        mask = re.search(r'0x[0-9a-f]+', line)
        require(len(factors) == 4 and mask is not None, 'Unrecognized product group')
        first, second, third, fourth = [f'mul({a}, {b})' for a, b in factors]
        expression = f'and(xor(xor({first}, {second}), xor({third}, {fourth})), {mask[0]})'
        statement = expression if group == 0 else f'xor(acc, {expression})'
        require(line == f'acc := {statement}', 'Candidate XOR tree changed')
        selected = selected_bits(mask[0])
        require(len(selected) == 64, 'Unexpected parity mask width')
        for left, right in factors:
            product = monomials(masks[left], masks[right])
            weights = Counter(degree for _, _, degree in product)
            degrees = sorted(weights)
            largest = max(weights.values())
            require(largest < 16 and degrees[-1] + 3 < 256, 'Coefficient carry is possible')
            require(all(higher - lower >= 4 for lower, higher in pairwise(degrees)),
                    'Multiplication digits overlap')
            require(set(degrees).issubset(selected), 'A required coefficient is masked away')
            carries = {degree + offset for degree in degrees for offset in (1, 2, 3)}
            require(not selected.intersection(carries), 'Parity mask also selects a carry bit')
            greatest_coeff = max(greatest_coeff, largest)
            projection ^= product
    for bit, line in enumerate(kernel[13:], start=60):
        require(line == f'acc := xor(acc, and(shl({bit}, b), sub(0, and(shr({bit}, a), 1))))',
                'Unrecognized high-bit correction')
        projection ^= monomials((bit,), PACKED)
    return projection, greatest_coeff


def certify(accepted, candidate):
    old = accepted_polynomial(bind(accepted, ACCEPTED))
    new, largest = candidate_polynomial(bind(candidate, CANDIDATE))
    require(old == new == monomials(range(64), PACKED), 'Carry-less polynomials differ')
    return {'scope': 'pinned_yul_source_replacement', 'monomials': len(new), 'largest_base16_coefficient': largest,
            'official_evm_equivalence': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('accepted', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(certify(json.loads(args.accepted.read_text()), json.loads(args.candidate.read_text()))))
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
