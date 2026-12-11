"""Independent packed-word counterexample queries; never an official EVM verdict.

Run with Python 3 and a locally installed libz3. Each query uses a fresh
context and a bounded timeout. Any SAT/UNKNOWN on a required lemma fails.
"""
import ctypes as C
import ctypes.util
import json
import time

W = 256
Q = 12289


def rep(v):
    return sum(v << (16*i) for i in range(16))


def bv(n, w=W):
    return f"(_ bv{n} {w})"


def op(s, *xs):
    return "(" + s + " " + " ".join(xs) + ")"


def ext(x, i):
    return f"((_ extract {16*i+15} {16*i}) {x})"


def conj(xs):
    return op("and", *xs)


def mk_queries():
    G, L, B, CENT, P = map(bv, [rep(32768), rep(32767), rep(20479), rep(26623), rep(Q)])
    header = "(set-logic QF_BV)\n(set-option :timeout 1500)\n" + "".join(
        f"(declare-fun {x} () (_ BitVec 256))\n" for x in ("x", "h", "s"))
    hcanon = conj([op("bvult", ext(a,i), bv(Q,16)) for a in ("h","s") for i in range(16)])
    xcanon = conj([op("bvult", ext("x",i), bv(Q,16)) for i in range(16)])
    bad = op("bvand", op("bvor","x",op("bvadd",op("bvand","x",L),B)),G)
    d = op("bvsub",op("bvor","h",G),"s")
    diff = op("bvand",op("bvadd",d,op("bvmul",op("bvlshr",op("bvand",op("bvnot",d),G),bv(15)),bv(Q))),L)
    m = op("bvmul",op("bvlshr",op("bvand",op("bvadd","x",CENT),G),bv(15)),bv(32767))
    mag = op("bvxor","x",op("bvand",m,op("bvxor","x",op("bvsub",P,"x"))))
    for i in range(16):
        x,h,s = map(lambda a: ext(a,i), ("x","h","s"))
        q = bv(Q,16)
        expected = op("ite",op("bvuge",h,s),op("bvsub",h,s),op("bvsub",op("bvadd",h,q),s))
        magref = op("ite",op("bvugt",x,bv(6144,16)),op("bvsub",q,x),x)
        cases = (
            ("range","true",ext(bad,i),op("ite",op("bvuge",x,q),bv(32768,16),bv(0,16))),
            ("difference",hcanon,ext(diff,i),expected),
            ("magnitude",xcanon,ext(mag,i),magref),
        )
        for name,pre,lhs,rhs in cases:
            yield f"{name}/{i}", header+f"(assert {pre})\n(assert (distinct {lhs} {rhs}))\n(check-sat)\n", "unsat"
    # Deliberately wrong threshold and unconstrained input tests ensure a
    # counterexample is observable and canonicality is not silently assumed.
    yield "wrong_range_threshold", header+f"(assert (distinct {ext(bad,0)} (ite (bvuge {ext('x',0)} (_ bv12290 16)) (_ bv32768 16) (_ bv0 16))))\n(check-sat)\n", "sat"
    yield "unguarded_difference", header+f"(assert (distinct {ext(diff,0)} (ite (bvuge {ext('h',0)} {ext('s',0)}) (bvsub {ext('h',0)} {ext('s',0)}) (bvsub (bvadd {ext('h',0)} (_ bv12289 16)) {ext('s',0)}))))\n(check-sat)\n", "sat"


def run():
    path = ctypes.util.find_library("z3")
    if not path:
        raise RuntimeError("Local libz3 unavailable")
    lib = C.CDLL(path)
    lib.Z3_mk_config.restype = C.c_void_p
    lib.Z3_mk_context.argtypes = [C.c_void_p]
    lib.Z3_mk_context.restype = C.c_void_p
    lib.Z3_del_config.argtypes = [C.c_void_p]
    lib.Z3_del_context.argtypes = [C.c_void_p]
    lib.Z3_eval_smtlib2_string.argtypes = [C.c_void_p,C.c_char_p]
    lib.Z3_eval_smtlib2_string.restype = C.c_char_p
    counts = {}
    start = time.monotonic()
    for name,query,expected in mk_queries():
        cfg = lib.Z3_mk_config()
        ctx = lib.Z3_mk_context(cfg)
        lib.Z3_del_config(cfg)
        try:
            result = lib.Z3_eval_smtlib2_string(ctx,query.encode()).decode().strip()
        finally:
            lib.Z3_del_context(ctx)
        print(name,result,flush=True)
        if result != expected:
            raise AssertionError(f"{name}: expected {expected}, got {result}")
        counts[result] = counts.get(result,0)+1
    print(json.dumps({"scope":"source-level packed lanes only","results":counts,
                      "seconds":round(time.monotonic()-start,2),
                      "official_evm_equivalence":False}))


if __name__ == "__main__":
    run()
