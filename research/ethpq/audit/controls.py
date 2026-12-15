"""Reject mutations by semantics, independently of fixture identity."""
from ratchet import evm_miter as V, symbolic_evm as S
from kernel import evaluate, need, certify, Unsupported, basis
from composition import stack_height
import falcon
from vectors import GF, fal_cases


def rejection(rows, label, fn, message):
    try:
        fn()
    except Unsupported as error:
        need(message in str(error), f"unexpected rejection {error}")
        rows[label] = str(error)
    else:
        raise AssertionError("accepted mutation "+label)


def mutant(artifact, before, after):
    need(artifact["source"].count(before) == 1, "ambiguous mutation")
    return V.compile_source(artifact["source"].replace(before, after), artifact["compiler"])


def controls(artifact, code, paired, limits):
    rows = {}
    if artifact["target"] == GF:
        _, block, peak, _ = certify(code)
        # Prefix read, concrete destination, and arithmetic on the live return
        # token would invalidate summary substitution even with correct products.
        start, body, jump = block[:1], block[1:-1], block[-1:]
        def insert(ops):
            return evaluate(start + [(0, op, imm) for op, imm in ops]+body+jump)
        rejection(rows, "frame_escape", lambda: insert([(0x83, None)]), "below frame")
        rejection(rows, "return_in_data", lambda: insert([(0x82, None), (0x60, 1), (0x16, None)]),
                  "return address used")
        rejection(rows, "fixed_destination",
                  lambda: evaluate(block[:-1]+[(0, 0x50, None), (0, 0x60, 1)]+jump), "continuation")
        rejection(rows, "memory_effect", lambda: insert([(0x52, None)]), "unsupported instruction")
        stack_height(1024-peak, peak)
        rejection(rows, "stack_overflow", lambda: stack_height(1025-peak, peak), "stack fault")
        a, b, _ = basis()
        x, y = a.mask(0x1111111111111111), b.shift(-64).mask(0x1111111111111111)
        rejection(rows, "sixteen_contributors", lambda: x.product(y), "carry bound")
        v, _ = x.mask(0x1111111111111110).product(y)
        rejection(rows, "carry_bit", lambda: v.mask(2), "projection")
        rejection(rows, "pending_xor", lambda: v.combine(v, False), "unprojected")
        rejection(rows, "overlap", lambda: x.combine(x, True), "overlapping")
        rejection(rows, "nonlinear", lambda: x.product(x), "non-bilinear")
        if "sar(255," in artifact["source"]:
            before, after = "shl(255,a)", "shl(254,a)"
            rejection(rows, "wrong_sign_mask",
                      lambda: certify(mutant(artifact, "sar(255,shl(255,a))", "sar(254,shl(255,a))")),
                      "unsupported SAR")
        else:
            before, after = ("and(a,8)", "and(a,0)") if paired else ("and(a,15)", "and(a,7)")
        rejection(rows, "lost_coefficient", lambda: certify(mutant(artifact, before, after)),
                  "bilinear map")
        # Outer-code counterexamples must still fail even with a certified block.
        from vectors import differential
        for label, old, new in (("selector", "0xebfa1a74))", "0xebfa1a75))"),
                                ("ignored_claim", "mstore(32, eq(", "mstore(32, xor(")):
            m = mutant(artifact, old, new)
            certify(m)
            rejection(rows, label, lambda: differential(m, limits, GF), "scalar differential")
    else:
        rejection(rows, "collision", lambda: falcon.masks((0, 2, 4)), "collision")
        rejection(rows, "truncation", lambda: falcon.masks((0, 8)), "truncated")
        rejection(rows, "dropped_lane", lambda: falcon.bounds(falcon.GROUPS[:-1]), "partition")
        rejection(rows, "digit_weight", lambda: falcon.bounds(repunit=falcon.ONES-1), "column")
        for label, before, after in [
            ("wrong_selector", "0x254db0af", "0x254db0ae"),
            ("short_guard", "3076", "3075"),
            ("bad_s2", "iszero(badS2)", "iszero(invalidRange)"),
            ("range_revert", "if invalidRange", "if badS2"),
            ("centering", ")),12289)", ")),12288)"),
            ("threshold", "34034726", "34034725")
        ]:
            m = mutant(artifact, before, after)
            rejection(rows, label, lambda: falcon.link(m, paired), "DAG mismatch")
            if label == "threshold":
                data, expected = list(fal_cases())[3]
                need(S.run_concrete(code, data, limits)[:2] == (True, expected)
                     and int.from_bytes(expected, "big") == 1
                     and S.run_concrete(m, data, limits)[:2] == (True, bytes(32)), "threshold witness")
        if paired:
            digits = "0x"+format(falcon.ONES, "064x")
            m = mutant(artifact, digits, hex(falcon.ONES-1))
            rejection(rows, "repunit_bytecode", lambda: falcon.link(m, True), "DAG mismatch")
    return rows
