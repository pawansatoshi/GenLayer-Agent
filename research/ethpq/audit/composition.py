"""Research-only GF(2) summary on the stock executor's actual call states."""
import time
import z3
from ratchet import evm_miter as V, symbolic_evm as S
from kernel import certify, need, U64, LANES


def refute(formulas, label):
    s = z3.SolverFor("QF_BV")
    s.set(timeout=20000, rlimit=16000000)
    s.add(*formulas)
    start = time.monotonic()
    result = s.check()
    stats = s.statistics()
    row = dict(check=label, result=str(result), seconds=round(time.monotonic()-start, 4),
               stats={key: stats.get_key_value(key) for key in stats.keys()
                      if key in ("max memory", "rlimit count", "sat conflicts", "num allocs")})
    need(result == z3.unsat, f"{row} {s.reason_unknown() if result == z3.unknown else ''}")
    return row


def convolution(a, b):
    # a_i times b shifted by i. No bit can reach degree 127.
    y = z3.ZeroExt(64, b)
    terms = [z3.SignExt(127, z3.Extract(i, i, a)) & (y << i) for i in range(64)]
    while len(terms) > 1:
        terms = [x ^ y for x, y in zip(terms[::2], terms[1::2])]
    return terms[0]


def summary(a, b):
    x = z3.Extract(63, 0, S.bv(a))
    return z3.Concat(*[convolution(x, z3.Extract(i+63, i, S.bv(b))) for i in (192, 64)])


def stack_height(prefix, peak):
    need(0 <= prefix and prefix+peak <= S.MAX_STACK, "possible stack fault")
    return prefix+peak


def formula_coverage(outcomes):
    return z3.Or(*[z3.And(*o.path) for o in outcomes])


def prove(code, loaded):
    entry, block, peak, products = certify(code)
    limits = V.target_limits(loaded["target"])
    shared = S.Shared(S.Calldata())
    calls = []
    extra_gas = sum(S.STATIC_GAS[op] for _, op, _ in block)

    class Composed(S.Machine):
        def jump(self, st, dest):
            dest = super().jump(st, dest)
            if dest != entry:
                return dest
            need(len(st.stack) >= 3, "missing arguments")
            ret, b, a = st.stack[-3:]
            need(type(ret) is int and ret in self.jumpdests and ret < entry, "continuation")
            depth = stack_height(len(st.stack)-3, peak)
            bad = z3.Or(S.bv(a) & S.bv(~U64) != 0,
                        S.bv(b) & S.bv(~(LANES << 64)) != 0)
            row = refute(shared.axioms() + list(st.path) + [z3.simplify(bad, flat=False)],
                         f"domain {len(calls)+1}")
            calls.append(dict(row, peak_stack=depth, return_pc=ret, from_pc=st.pc))
            st.steps += len(block)
            self.total_steps += len(block)
            need(st.steps <= self.max_steps_path and self.total_steps <= self.max_steps_total,
                 "symbolic step limit")
            st.gas += extra_gas
            st.stack[-3:] = [summary(a, b)]
            return ret

    with S.unflattened():
        ref = S.execute(loaded["reference"], shared, "reference", limits)
        cand = Composed(code, shared, "independent", limits).run()
        need(calls and not shared.sym_hashes, "no summary or unsupported hashes")
        checks = []
        for name, paths in [("reference", ref), ("candidate", cand)]:
            need(any(o.ok for o in paths), "missing success path")
            checks.append(refute(shared.axioms() + [z3.Not(formula_coverage(paths))], name+" coverage"))
        pairs = []
        for i, r in enumerate(ref):
            for j, c in enumerate(cand):
                m = V.mismatch(r, c)
                label = f"pair {i}/{j}"
                if m is None:
                    pairs.append(dict(check=label, result="identical observable"))
                else:
                    pairs.append(refute(shared.axioms()+list(r.path)+list(c.path)+[m], label))
    return dict(entry=entry, kernel_instructions=len(block), kernel_peak_words=peak,
                product_bounds=products, domain_checks=calls, coverage=checks, pairs=pairs,
                summary_gas=[c.gas for c in cand if c.ok],
                reference_paths=len(ref), candidate_paths=len(cand))
