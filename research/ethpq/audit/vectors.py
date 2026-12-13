"""Differential cases against mathematical oracles, independent of the Yul."""
from functools import reduce
from operator import xor
from random import Random

from ratchet import symbolic_evm as S
from kernel import need, U64

GF = "leanpcs-gf128-mulfield-coset8-evm"
FAL = "ethfalcon-normalize512-evm"


def pack(nums):
    return b"".join(v.to_bytes(32, "big") for v in nums)


def polynomial(a, b):
    out = 0
    for i in range(64):
        if b >> i & 1:
            out ^= a << i
    return out


def mod(p):
    while p.bit_length() > 64:
        p ^= ((1 << 64) | 0x1b) << (p.bit_length()-65)
    return p


def field(a, b):
    x, y, u, v = a & U64, a >> 64, b & U64, b >> 64
    high = polynomial(y, v)
    return mod(polynomial(x, u) ^ high) | (
        mod(polynomial(x, v) ^ polynomial(y, u) ^ (high << 1)) << 64)


def gf_cases():
    rng = Random(0x698522)
    sel = bytes.fromhex("ebfa1a74")
    for i in range(12):
        for bit in (128, 255):
            words = [0]*12
            words[i] = 1 << bit
            yield sel+pack(words), None
    edges = [0, 1, 15, 16, U64, 1 << 64, 1 << 127, (1 << 128)-1]
    for i in range(128):
        w = [rng.getrandbits(128) if i >= len(edges) else edges[(j+i) % len(edges)]
             for j in range(11)]
        claim = reduce(xor, w[:8]) ^ (i % 2)
        data = sel+pack(w+[claim])
        row = w[:8]
        for ch in w[8:]:
            row = [field(x, ch) ^ y for x, y in zip(row[::2], row[1::2])]
        yield data+bytes(i % 31), pack([row[0], int(i % 2 == 0)])
    for n in (0, 1, 3, 4, 35, 355, 356, 387):
        yield data[:n], None
    yield bytes(4)+data[4:], None


def fal_case(a, b, h):
    def compact(seq):
        return pack([sum(x << (16*j) for j, x in enumerate(seq[i:i+16]))
                     for i in range(0, 512, 16)])
    data = bytes.fromhex("254db0af")+compact(a)+compact(b)+compact(h)
    if max(a+h) >= 12289:
        return data, None
    def energy(x):
        return ((x+6144) % 12289 - 6144)**2
    norm = sum(energy(x-y) + energy(z) for x, y, z in zip(h, a, b))
    return data, pack([int(max(b) < 12289 and norm <= 34034726)])


def fal_cases():
    rng = Random(0x698495)
    # The equality decomposition was also reported by eser07 on pnp.fun #280.
    for entries in ([5832, 150, 1], [5833, 89, 54], [5833, 89, 54, 1]):
        for vector in range(3):
            words = [[0]*512 for _ in range(3)]
            for i, x in zip((0, 15, 16, 511), entries):
                words[vector][i] = x
            yield fal_case(*words)
    for k in range(16):
        for vector in range(3):
            w = [[0]*512 for _ in range(3)]
            w[vector][16*(31 if k % 2 else 0)+k] = (12289, 32768, 65535)[k % 3]
            yield fal_case(*w)
    for x in (0, 1, 6143, 6144, 6145, 12287, 12288, 12289, 65535):
        for vector in range(3):
            w = [[0]*512 for _ in range(3)]
            w[vector] = [x]*512
            yield fal_case(*w)
    for i in range(48):
        a = [rng.randrange(12289) for _ in range(512)]
        m = (200, 310, 6144)[i % 3]
        b = [rng.randint(-m, m) % 12289 for _ in a]
        h = [(x+rng.randint(-m, m)) % 12289 for x in a]
        data, answer = fal_case(a, b, h)
        yield data+bytes(i % 13), answer
    for n in (0, 1, 3, 4, 1027, 1028, 2051, 2052, 3075):
        yield data[:n], None
    yield bytes(4)+data[4:], None
    yield fal_case([12289]*512, [65535]*512, [0]*512)


def differential(code, limits, target):
    counts = dict(success_true=0, success_false=0, reverted=0)
    for data, answer in (gf_cases() if target == GF else fal_cases()):
        ok, ret, _, _ = S.run_concrete(code, data, limits)
        need((ok, ret) == (answer is not None, answer or b""), "scalar differential")
        counts[("success_true" if ret[-1] else "success_false") if ok else "reverted"] += 1
    need(min(counts.values()) > 0, "missing behavior")
    return counts
