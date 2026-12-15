"""Exact Falcon expression linkage and bounded sparse-square argument.

Reuses our pinned reference/candidate interpreters from 89bb261. The new
model has one horizontal sum per *pair* of words, no rotations or complements.
"""
import contextlib
import io
import json

import z3
import falcon_sparse_composition as old
import falcon_all_length_bridge as reference
from falcon_sparse_square_screen import GROUPS
from composition import refute
from kernel import need

Q = 12289
HALF = Q // 2
BOUND = 34034726
ONES = sum(1 << (32*i) for i in range(8))
LOW = sum(32767 << (16*i) for i in range(16))
HI = LOW ^ ((1 << 256)-1)


def masks(group):
    """Check each diagonal against EVERY cross product before truncating."""
    need(group and tuple(sorted(set(group))) == group, "invalid group")
    shifts = [16*(j-group[0]) for j in group]
    for s in shifts:
        target = 2*s
        need(target+26 <= 256, "truncated diagonal")
        below = 0
        for u in shifts:
            for v in shifts:
                if u == v == s:
                    continue
                if u+v < target:
                    below += HALF**2 << (u+v)
                else:
                    need(u+v >= target+26, "diagonal collision")
        need(below < 1 << target, "carry into diagonal")
    return (sum(8191 << s for s in shifts),
            sum(((1 << 26)-1) << (2*s) for s in shifts))


def bounds(groups=GROUPS, repunit=ONES):
    need(sorted(j for group in groups for j in group) == list(range(16)), "lane partition")
    need(HALF < 8192 and HALF**2 < 1 << 26, "projection width")
    need(32*HALF**2 < 1 << 32 and 1024*HALF**2 < 1 << 256, "norm overflow")
    # Each nonnegative base-2^32 digit is a sum over a subset of 32 squares.
    # Multiplication by the repunit produces prefix sums before truncation.
    for g in groups:
        masks(g)
    need(0 <= repunit < 1 << 256, "repunit width")
    for k in range(8):
        need(((repunit << (32*k)) >> 224) & 0xffffffff == 1, "wrong column weight")
    # d = 2^15 + h - s. A negative h-s selects +q only when d < 2^15.
    need(32768-(Q-1) >= 0 and max(32767+Q, 32768+Q-1) < 65536, "difference")
    need(32767+20479 < 65536 and Q-1+26623 < 65536, "lane carry")
    return dict(squares_per_fold=32, max_digit=32*HALF**2,
                max_norm=1024*HALF**2, groups=groups)


def model(d):
    C, op = d.c, d.op
    def repeat(x):
        return C(sum(x << (16*i) for i in range(16)))

    def bad(w):
        biased = op("add", op("and", w, C(LOW)), repeat(32768-Q))
        return op("and", op("or", w, biased), C(HI))

    def square(w):
        flags = op("shr", C(15), op("and", op("add", w, repeat(32768-HALF-1)), C(HI)))
        mask = op("mul", flags, C(32767))
        v = op("xor", w, op("and", mask, op("xor", w, op("sub", repeat(Q), w))))
        packed = C(0)
        for group in GROUPS:
            gather, keep = masks(group)
            x = op("and", op("shr", C(16*group[0]), v), C(gather))
            p = op("mul", x, x)
            packed = op("add", packed, op("and", p, C(keep)) if len(group) > 1 else p)
        return packed

    guard = op("or", d.node("callvalue"),
               op("or", op("lt", d.node("calldatasize"), C(3076)),
                  op("xor", op("shr", C(224), d.node("calldata", 0)), C(0x254db0af))))
    invalid, bad_b, total = C(0), C(0), C(0)
    for i in range(32):
        s, b, h = (d.node("calldata", 4+32*i+off) for off in (0, 1024, 2048))
        invalid = op("or", invalid, op("or", bad(s), bad(h)))
        bad_b = op("or", bad_b, bad(b))
        diff = op("sub", op("or", h, C(HI)), s)
        carry = op("shr", C(15), op("and", op("not", diff), C(HI)))
        diff = op("and", op("add", diff, op("mul", carry, C(Q))), C(LOW))
        pair = op("add", square(diff), square(op("and", b, C(LOW))))
        total = op("add", total, op("shr", C(224), op("mul", C(ONES), pair)))
    result = op("and", op("iszero", bad_b), op("iszero", op("gt", total, C(BOUND))))
    return {(frozenset({(guard, True)}), False, 0, None),
            (frozenset({(guard, False), (invalid, True)}), False, 0, None),
            (frozenset({(guard, False), (invalid, False)}), True, 32, result)}


def link(code, paired):
    d = old.DAG()
    paths, steps = old.execute(code, d)
    need(paths == (model(d) if paired else old.expected(d)), "compiled Falcon DAG mismatch")
    return dict(candidate_paths=len(paths), steps=steps, dag_nodes=len(d.nodes))


def bridge():
    need(__debug__ and old.Q == Q and old.BOUND == BOUND and old.MAX == HALF, "pinned assumptions")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        reference.main()
    rows = [json.loads(line) for line in out.getvalue().splitlines()]
    need(rows[-1]["reference_paths"] == 7 and rows[-1]["length_domains"] == 5, "reference paths")
    n, sel = z3.BitVec("length32", 32), z3.BitVec("selector32", 32)
    valid = sel == 0x254db0af
    abi = z3.And(z3.UGE(n, 3076), valid)
    # Overapproximate selector for lengths below four, where it is irrelevant.
    short = z3.ULT(n, 4)
    middle = z3.And(z3.UGE(n, 4), z3.ULT(n, 3076))
    parts = [short, z3.And(middle, valid), z3.And(middle, z3.Not(valid)),
             z3.And(z3.UGE(n, 3076), z3.Not(valid)), abi]
    rows.append(refute([z3.Not(z3.PbEq([(p, 1) for p in parts], 1))], "ABI partition"))
    rows.append(refute([abi != z3.Not(z3.Or(z3.ULT(n, 3076), (sel ^ 0x254db0af) != 0))],
                       "nonpayable guard at zero callvalue"))
    # A noncanonical b makes the output false even if packed arithmetic wraps.
    bad, ref, packed = z3.BitVecs("invalid_b ref_norm packed_norm", 256)
    rows.append(refute([z3.Implies(bad == 0, ref == packed),
                        z3.And(bad == 0, z3.ULE(ref, BOUND)) !=
                        z3.And(bad == 0, z3.Not(z3.UGT(packed, BOUND)))], "gated output"))
    return dict(bounds=bounds(), reference=rows)
