"""Two bit-exact ML-DSA decoder hypotheses independent of the active research branches."""

import random
from collections import defaultdict

TARGET = "ethdilithium-bitunpack-evm"
JOBS = {
    "decoder-grouped-permutation-v2": "grouped-permutation",
    "decoder-serial-byte-routing-v2": "serial-lane-masks",
}
FIELD = (1 << 18) - 1


def displacement_groups():
    groups = defaultdict(int)
    for bit in range(144):
        source = 248 - 8 * (bit // 8) + bit % 8
        destination = 32 * (bit // 18) + bit % 18
        groups[destination - source] |= 1 << source
    return sorted(groups.items())


def byte_pieces():
    for i in range(18):
        first = 8 * i
        lane, offset = divmod(first, 18)
        lower = min(8, 18 - offset)
        pieces = [(0, 32 * lane + offset, lower)]
        if lower < 8:
            pieces.append((lower, 32 * (lane + 1), 8 - lower))
        yield i, pieces


def shifted(word, delta):
    return word << delta if delta >= 0 else word >> -delta


def decode_family(family, data):
    if family == "grouped-permutation":
        word = int.from_bytes(data + bytes(14), "big")
        result = 0
        for delta, mask in displacement_groups():
            result |= shifted(word & mask, delta)
        return result
    if family != "serial-lane-masks":
        raise ValueError("Unknown decoder family")
    result = 0
    for i, pieces in byte_pieces():
        for offset, destination, bits in pieces:
            result |= ((data[i] >> offset) & ((1 << bits) - 1)) << destination
    return result


def verify(family):
    rng = random.Random(69812)
    vectors = [0, (1 << 144) - 1, *[1 << bit for bit in range(144)]]
    for _ in range(256):
        vectors.append(rng.getrandbits(144))
    for value in vectors:
        data = value.to_bytes(18, "little")
        expected = sum(((value >> (18*i)) & FIELD) << (32*i) for i in range(8))
        if decode_family(family, data) != expected:
            raise ValueError("Decoder differs from independent bit extraction")
    return len(vectors)


def shift_source(expr, delta):
    if delta > 0:
        return f"shl({delta}, {expr})"
    if delta < 0:
        return f"shr({-delta}, {expr})"
    return expr


def source(family):
    lines = [
        "// SPDX-License-Identifier: CC0-1.0 OR MIT OR Apache-2.0",
        '// ZKNox ETHDILITHIUM bitUnpack18 interface. Independently generated bit routing.',
        'object "IndependentBitUnpack" { code {',
        '  if or(lt(calldatasize(), 580), xor(shr(224, calldataload(0)), 0xd84a9a2c)) { revert(0, 0) }',
        '  for { let p := 4 } lt(p,580) { p := add(p,18) } {',
        '    let input := calldataload(p)',
        '    let out := 0',
    ]
    if family == "grouped-permutation":
        for delta, mask in displacement_groups():
            expression = shift_source(f"and(input,{mask:#x})", delta)
            lines.append(f'    out := or(out,{expression})')
    elif family == "serial-lane-masks":
        for i, pieces in byte_pieces():
            lines.append(f'    {{ let current := byte({i},input)')
            for offset, destination, bits in pieces:
                expression = f'and({shift_source("current",-offset)},{((1<<bits)-1):#x})' if bits < 8 else 'current'
                lines.append(f'      out := or(out,{shift_source(expression,destination)})')
            lines.append("    }")
    else:
        raise ValueError("Unknown decoder family")
    lines.extend(('    mstore(msize(),out)', '  }', '  return(0,1024)', '} }'))
    return "\n".join(lines) + "\n"
