"""Research-only full-radix-16 paired carryless multiplication.

The coset scaffold supplies a 64-bit a and B containing two 64-bit lanes
at bits 64..127 and 192..255.  Unlike the earlier r4-bottom kernel, this
variant retains all 64 input bits and corrects the only possible radix-16
carry chain in each residue-pair product. It makes no EVM proof or gas claim.
"""
import argparse
import json
import random
from collections import Counter
from pathlib import Path

M64 = (1 << 64) - 1
WORD = (1 << 256) - 1
LANES = M64 | (M64 << 128)
MASKS = tuple(sum(1 << i for i in range(r, 64, 4)) for r in range(4))
PARITY = tuple(sum(1 << i for i in range(r, 256, 4)) for r in range(4))


def reference(a, b):
    out = 0
    for i in range(64):
        if (a >> i) & 1:
            out ^= b << i
    return out


def fullness(x):
    """AND-reduce 16 positions of each residue in both independent lanes."""
    for k in (4, 8, 16, 32):
        x &= x >> k
    return x & (15 | (15 << 128))


def flag_product(a_flags, b_flags):
    result = 0
    for i in range(4):
        result ^= (b_flags << i) & -(a_flags >> i & 1)
    return result


def evaluate(a, b):
    if not 0 <= a <= M64 or b < 0 or b & ~LANES:
        raise ValueError('Input outside the paired kernel domain')
    result = 0
    for r in range(4):
        for s in range(4):
            p = (a & MASKS[r]) * (b & (MASKS[s] | (MASKS[s] << 128)))
            result ^= p & PARITY[(r+s) % 4]
    flags = flag_product(fullness(a), fullness(b))
    return (result ^ (flags << 64) ^ (flags << 68)) & WORD


def certificate():
    """Check the complete coefficient geometry, not just sampled inputs.

    Each residue pair is a convolution of two 16-bit sequences with digit
    spacing 4. The maximum coefficient 16 occurs only at index 15, iff
    both sequences are all ones. Then the next coefficients are 15 and
    14, so the carry propagates exactly twice; parity flips at indices
    16 and 17. If either sequence is not full, every coefficient <=15.
    The two lane products are disjoint and fit in 256 bits.
    """
    terms = set()
    for r in range(4):
        for s in range(4):
            for lane in (0, 128):
                pairs = {(i, j, i+j) for i in range(r, 64, 4)
                         for j in range(lane+s, lane+64, 4)}
                degrees = Counter(d for _, _, d in pairs)
                start = r+s+lane
                expected = {start+4*k: min(k+1, 31-k) for k in range(31)}
                if degrees != expected or max(degrees) > 254:
                    raise ValueError('Unexpected coefficient geometry')
                if terms & pairs:
                    raise ValueError('Duplicate monomials')
                terms |= pairs
    expected = {(i, j, i+j) for i in range(64)
                for j in (*range(64), *range(128,192))}
    if terms != expected:
        raise ValueError('Incorrect monomial coverage')
    # Exhaustively verify the coefficient carry propagation when saturated.
    carry = 0
    flips = []
    for k in range(32):
        coeff = min(k+1, 31-k) if k < 31 else 0
        digit = coeff + carry
        if (digit ^ coeff) & 1:
            flips.append(k)
        carry = digit >> 4
    if flips != [16, 17] or carry:
        raise ValueError('Unexpected carry chain')
    return {'scope':'source_kernel_geometry', 'monomials':len(terms),
            'saturated_carry_parity_indices':flips, 'integer_products':16,
            'official_evm_equivalence':False}


def yul_source():
    lines = ['function pcl(a, B) -> acc {', '    let b := shr(64, B)']
    for i,m in enumerate(MASKS):
        lines += [f'    let a{i} := and(a, {m:#x})',
                  f'    let b{i} := and(b, {(m|(m<<128)):#x})']
    for residue in range(4):
        p = [f'mul(a{i}, b{(residue-i)%4})' for i in range(4)]
        e = f'and(xor(xor({p[0]}, {p[1]}), xor({p[2]}, {p[3]})), {PARITY[residue]:#x})'
        lines.append(f'    acc := {e if residue == 0 else f"xor(acc, {e})"}')
    for name in ('a','b'):
        lines.append(f'    let {name}f := {name}')
        for k in (4,8,16,32):
            lines.append(f'    {name}f := and({name}f, shr({k}, {name}f))')
    lines += ['    af := and(af, 15)', f'    bf := and(bf, {(15|(15<<128)):#x})',
              '    let flags := and(bf, sub(0, and(af, 1)))']
    for k in (1,2,3):
        lines.append(f'    flags := xor(flags, and(shl({k}, bf), sub(0, and(shr({k}, af), 1))))')
    lines += ['    acc := xor(acc, xor(shl(64, flags), shl(68, flags)))', '}']
    return '\n'.join(lines) + '\n'



def packed_nibble_evaluate(a, b):
    """Fifteen-digit main products plus carry-free four-bit correction."""
    if not 0 <= a <= M64 or b < 0 or b & ~LANES:
        raise ValueError('Input outside the paired kernel domain')
    result = 0
    for r in range(4):
        for s in range(4):
            p = (a & (MASKS[r] & ~15)) * (b & (MASKS[s] | MASKS[s] << 128))
            result ^= p & PARITY[(r+s) % 4]
    low = a & 15
    for m in MASKS:
        result ^= low * (b & (m | m << 128))
    return result


def packed_nibble_certificate():
    """Prove the coefficient bound and partition for this specific kernel.

    Main products contain at most 15 input bits on the left in each
    residue class. No radix-16 digit can overflow. For the correction,
    each 4-bit digit from low is replicated into disjoint groups by
    the sparse right operand, so integer multiplication is already
    carryless, including at the boundary between the two lanes.
    """
    terms = set()
    for r in range(4):
        for s in range(4):
            for lane in (0, 128):
                pairs = {(i,j,i+j) for i in range(4+r,64,4)
                         for j in range(lane+s,lane+64,4)}
                counts = Counter(d for _,_,d in pairs)
                if max(counts.values()) > 15 or any(
                    d % 4 != (r+s)%4 or d >= 256 for d in counts
                ) or terms & pairs:
                    raise ValueError('Main residue product geometry invalid')
                terms |= pairs
    for s in range(4):
        for lane in (0,128):
            pairs = {(i,j,i+j) for i in range(4)
                     for j in range(lane+s,lane+64,4)}
            if len({d for _,_,d in pairs}) != len(pairs) or terms & pairs:
                raise ValueError('Nibble product overlaps')
            terms |= pairs
    expected = {(i,j,i+j) for i in range(64)
                for j in (*range(64),*range(128,192))}
    if terms != expected:
        raise ValueError('Incorrect monomial coverage')
    return {'scope':'source_kernel_geometry','monomials':len(terms),
            'max_main_coefficient':15,'integer_products':20,
            'official_evm_equivalence':False}


def packed_nibble_source():
    lines = ['function pcl(a, B) -> acc {', '    let b := shr(64, B)']
    for i,m in enumerate(MASKS):
        lines += [f'    let a{i} := and(a, {(m & ~15):#x})',
                  f'    let b{i} := and(b, {(m | m<<128):#x})']
    for residue in range(4):
        p = [f'mul(a{i}, b{(residue-i)%4})' for i in range(4)]
        e = f'and(xor(xor({p[0]}, {p[1]}), xor({p[2]}, {p[3]})), {PARITY[residue]:#x})'
        lines.append(f'    acc := {e if residue == 0 else f"xor(acc, {e})"}')
    lines += ['    let low := and(a, 15)',
              '    acc := xor(acc, xor(xor(mul(low, b0), mul(low, b1)), xor(mul(low, b2), mul(low, b3))))', '}']
    return '\n'.join(lines) + '\n'


def differential(evaluator=evaluate):
    cases = [(1<<i,1<<j) for i in range(64) for j in (*range(64), *range(128,192))]
    # All 16 patterns of full residue groups in a and in each b lane.
    groups = [sum(m for i,m in enumerate(MASKS) if flags >> i & 1) for flags in range(16)]
    cases.extend((a, lo | hi<<128) for a in groups for lo in groups for hi in groups)
    rng = random.Random(698)  # reproducible non-security test vectors
    cases.extend((rng.getrandbits(64),rng.getrandbits(64)|rng.getrandbits(64)<<128) for _ in range(512))
    # Near-saturated inputs: one bit missing from a or either b lane.
    cases.extend((M64 ^ (1<<i), LANES) for i in range(64))
    cases.extend((M64, LANES ^ (1<<j)) for j in (*range(64), *range(128,192)))
    for a,b in cases:
        if evaluator(a,b) != reference(a,b):
            raise ValueError(f'Differential mismatch: {a:x}, {b:x}')
    return len(cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--yul',type=Path)
    parser.add_argument('--packed-nibble', action='store_true')
    args = parser.parse_args()
    result = packed_nibble_certificate() if args.packed_nibble else certificate()
    result['differential_cases'] = differential(packed_nibble_evaluate if args.packed_nibble else evaluate)
    if args.yul:
        args.yul.write_text(packed_nibble_source() if args.packed_nibble else yul_source())
    print(json.dumps(result,sort_keys=True))


if __name__ == '__main__':
    main()
