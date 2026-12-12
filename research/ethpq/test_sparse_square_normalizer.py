"""Exactness, refusal and real-artifact coverage for the research prototype."""
import json,random,unittest,hashlib
from pathlib import Path
import z3
from sparse_square_normalizer import normalize_extract,isolated_diagonal,lanes,support,inspect

class SparseSquareTests(unittest.TestCase):
    def prove(self,old,new):
        self.assertFalse(old.eq(new))
        solver=z3.SolverFor("QF_BV")
        solver.set(timeout=5000)
        solver.add(old!=new)
        self.assertEqual(solver.check(),z3.unsat)
    def test_small_unconditional(self):
        x=z3.BitVec("x",16)&0x303
        for lo in (0,16):
            if lo>=16:continue
            self.prove(z3.Extract(lo+3,lo,x*x),normalize_extract(z3.Extract(lo+3,lo,x*x)))
        y=z3.BitVec("y",24)&0x303
        self.prove(z3.Extract(19,16,y*y),normalize_extract(z3.Extract(19,16,y*y)))
    def test_concat_and_shift_support(self):
        a,b=z3.BitVecs("a b",3)
        x=z3.Concat(b,z3.BitVecVal(0,9),a)
        self.assertEqual(support(x),7|(7<<12))
        self.assertEqual(support(z3.LShR(x,2)),(7|(7<<12))>>2)
        self.assertEqual(support(x<<2),((7|(7<<12))<<2)&32767)
    def test_cross_term_overlap(self):
        self.assertIsNone(isolated_diagonal([(0,3),(8,3),(16,3)],21,16))
    def test_carry(self):
        self.assertIsNone(isolated_diagonal([(0,7),(8,7)],29,16))
    def test_nearby_higher_term(self):
        self.assertIsNone(isolated_diagonal([(0,3),(5,3)],7,0))
    def test_unsupported(self):
        a,b=z3.BitVecs("u v",32)
        for expr in (z3.Extract(7,0,a*b),z3.Extract(7,0,a*a),z3.Extract(7,0,(a+b)*(a+b))):
            self.assertTrue(expr.eq(normalize_extract(expr)))
    def test_partial_slice(self):
        a=z3.BitVec("p",24)&0x303
        self.prove(z3.Extract(17,16,a*a),normalize_extract(z3.Extract(17,16,a*a)))
    def test_exhaustive_small_layouts(self):
        # Exhaustive concrete semantics across all admitted 8-bit supports.
        count=0
        for mask in range(1,256):
            layout=lanes(mask)
            for lo in range(8):
                hi=min(lo+2,7)
                lane=isolated_diagonal(layout,hi,lo)
                if lane is None:continue
                s,w=lane
                for x in range(256):
                    x &=mask
                    self.assertEqual(((x*x)>>lo)&((1<<(hi-lo+1))-1),
                        (((x>>s)&((1<<w)-1))**2)&((1<<(hi-lo+1))-1))
                    count+=1
        self.assertGreater(count,0)
        print("exhaustive_checks",count)
    def test_wide_random_and_maximal(self):
        rng=random.Random(698)
        layout=[(0,13),(32,13),(96,13)]
        mask=sum(((1<<w)-1)<<s for s,w in layout)
        for s,w in layout:
            lo=2*s;hi=lo+25
            self.assertEqual(isolated_diagonal(layout,hi,lo),(s,w))
            for x in [0,mask]+[rng.getrandbits(256)&mask for _ in range(4096)]:
                self.assertEqual(((x*x)>>lo)&((1<<26)-1),((x>>s)&8191)**2)
    def test_modular_high_truncation(self):
        x=z3.BitVec("t",12)&0x303
        self.prove(z3.Extract(3,0,x*x),normalize_extract(z3.Extract(3,0,x*x)))

def artifact_inventory(path):
    from ratchet import symbolic_evm as S,evm_miter as V
    a=json.loads(Path(path).read_text())
    code=bytes.fromhex(a["bytecode"][2:])
    assert hashlib.sha256(code).hexdigest()=="847d3ffd86ed75d97e296ae9e07f98e3f611011be45c1f78236214d215c6c51b"
    assert V.compile_source(a["source"],a["compiler"])==code
    target=V.load_target(a["target"])
    shared=S.Shared(S.Calldata())
    outcomes=S.execute(code,shared,"candidate",V.target_limits(target["target"]))
    formulas=[x for o in outcomes for x in o.path]
    formulas.extend(term for o in outcomes if o.ok for _,term in S.chunk_terms(o.ret) if not isinstance(term,int))
    report,_=inspect(formulas)
    print(json.dumps(dict(stage="artifact_inventory",**report,official_equivalence=False,official_acceptance=False),sort_keys=True))
if __name__=="__main__":
    import sys
    path=sys.argv[1] if len(sys.argv)>1 else None
    result=unittest.main(argv=[sys.argv[0]],exit=False,verbosity=2).result
    if not result.wasSuccessful():raise SystemExit(1)
    if path:artifact_inventory(path)
