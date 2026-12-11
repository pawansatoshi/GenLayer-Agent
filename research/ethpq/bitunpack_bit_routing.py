"""Generate an ETHDILITHIUM decoder with disjoint group routing."""

import argparse
import random

FIELD = (1 << 18) - 1
REVERSE = tuple(
    (8 << level, sum(0xFF << (8 * i) for i in range(32) if not (i & (1 << level))))
    for level in range(5)
)


def routing_stages():
    offsets = [18 * i for i in range(8)]
    for width in (4, 2, 1):
        keep = sum(FIELD << offset for i, offset in enumerate(offsets) if not (i & width))
        move = sum(FIELD << offset for i, offset in enumerate(offsets) if i & width)
        gap = 14 * width
        offsets = [offset + gap if i & width else offset for i, offset in enumerate(offsets)]
        yield gap, keep, move
    assert offsets == [32 * i for i in range(8)]


def route(block):
    word = int.from_bytes(block + bytes(14), "big")
    for shift, mask in REVERSE:
        swapped = (word ^ (word >> shift)) & mask
        word ^= swapped ^ (swapped << shift)
    for shift, keep, move in routing_stages():
        word = (word & keep) | ((word & move) << shift)
    return word


def check():
    rng = random.Random(698)
    vectors = [0, (1 << 144) - 1]
    vectors.extend(1 << i for i in range(144))
    vectors.extend(rng.getrandbits(144) for _ in range(256))
    for value in vectors:
        expected = sum(((value >> (18 * i)) & FIELD) << (32 * i) for i in range(8))
        assert route(value.to_bytes(18, "little")) == expected, value
    return len(vectors)


def source():
    lines = [
        '// SPDX-License-Identifier: MIT',
        'object "Route18" { code {',
        '    if or(lt(calldatasize(), 580), iszero(eq(shr(224, calldataload(0)), 0xd84a9a2c))) { revert(0, 0) }',
        '    for { let p := 4 } lt(p, 580) { p := add(p, 18) } {',
        '        let x := and(calldataload(p), not(sub(shl(112, 1), 1)))',
    ]
    for shift, mask in REVERSE:
        lines.append(f'        {{ let t := and(xor(x, shr({shift}, x)), {mask:#x}) x := xor(x, xor(t, shl({shift}, t))) }}')
    for shift, keep, move in routing_stages():
        lines.append(f'        x := or(and(x, {keep:#x}), shl({shift}, and(x, {move:#x})))')
    lines.extend(('        mstore(msize(), x)', '    }', '    return(0, 1024)', '} }'))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args().check:
        print(f"independent vectors: {check()}")
    else:
        print(source(), end="")
