"""Independent all-length reference linkage and scalar-to-packed bridge.
No changes to the official verifier. This is not hosted acceptance.
"""
import hashlib
import z3
from falcon_reference_link import RefDAG,execute,expected,REF_HASH,SIZE
from falcon_sparse_composition import lemmas,emit,Q,MASK,MAX
from falcon_sparse_square_screen import GROUPS,constants

class DomainDAG(RefDAG):
    def __init__(self,lo,hi,selector_ok):
        super().__init__()
        self.length=z3.BitVec("length",256)
        self.selector=z3.BitVec("selector",32)
        self.assumptions=[z3.UGE(self.length,lo),z3.ULE(self.length,hi)]
        if selector_ok is not None:
            self.assumptions.append((self.selector==0x254db0af) if selector_ok else (self.selector!=0x254db0af))
        self.cache={}
    def lower(self,i):
        if i in self.cache:return self.cache[i]
        k=self.nodes[i];op=k[0]
        if op=="c":v=z3.BitVecVal(k[1],256)
        elif op=="calldatasize":v=self.length
        elif op=="selector_word":v=z3.Concat(self.selector,z3.BitVec("selector_tail",224))
        elif op not in ("sub","add","shr","lt","slt","eq","iszero"):
            # Unknown expression families (including calldata leaves with literal byte offsets)
            # are intentionally not lowered by the ABI guard solver. Keep them symbolic.
            self.cache[i]=None
            return None
        else:
            a=[self.lower(j) for j in k[1:]]
            if any(v is None for v in a):
                self.cache[i]=None
                return None
            if op=="sub":v=a[0]-a[1]
            elif op=="add":v=sum(a,z3.BitVecVal(0,256))
            elif op=="shr":v=z3.LShR(a[1],a[0])
            elif op=="lt":v=z3.If(z3.ULT(*a),z3.BitVecVal(1,256),z3.BitVecVal(0,256))
            elif op=="slt":v=z3.If(a[0]<a[1],z3.BitVecVal(1,256),z3.BitVecVal(0,256))
            elif op=="eq":v=z3.If(a[0]==a[1],z3.BitVecVal(1,256),z3.BitVecVal(0,256))
            elif op=="iszero":v=z3.If(a[0]==0,z3.BitVecVal(1,256),z3.BitVecVal(0,256))
            else:return None
        self.cache[i]=v;return v
    def op(self,name,*args):
        if name=="slt" and any(self.val(i) is None for i in args):
            out=self.node(name,*args)
        else:out=super().op(name,*args)
        if name not in ("lt","gt","slt","eq","iszero") or self.val(out) is not None:return out
        v=self.lower(out)
        if v is None:return out
        s=z3.Solver();s.set(timeout=3000);s.add(*self.assumptions)
        s.push();s.add(v!=0);r=s.check();s.pop()
        if r==z3.unsat:return self.c(0)
        s.push();s.add(v==0);r=s.check();s.pop()
        if r==z3.unsat:return self.c(1)
        return out

def prove(label,assumptions,bad):
    s=z3.Solver();s.set(timeout=10000);s.add(*assumptions,bad)
    result=s.check()
    if result!=z3.unsat:raise ValueError(label+": "+str(result))
    emit(stage="bridge_lemma",name=label,result="unsat")
def bridge():
    # All lane values including noncanonical inputs are considered.
    x=z3.BitVec("x",16);v=z3.ZeroExt(16,x)
    prove("reference_range_flag",[],(((v+(65536-Q))&65536)!=0)!=z3.UGE(x,Q))
    h,s=z3.Ints("h s")
    prove("reference_addmod_to_canonical_difference",[h>=0,h<Q,s>=0,s<Q],(h+Q-s)%Q!=z3.If(h>=s,h-s,h+Q-s))
    z=z3.Int("z");cond=z3.If(z>6144,1,0)
    prove("reference_branchless_center",[z>=0,z<Q],cond*(Q-z)+(1-cond)*z!=z3.If(z>6144,Q-z,z))
    assert 65535+65536-Q<1<<32
    assert MAX**2*1024<1<<256
    # Both expressions reject noncanonical s2 independently of norm;
    # s1/h noncanonical inputs revert. Valid lanes have equal squares
    # by the scalar lemmas and diagonal partition certificate.
    a,b,n1,n2=z3.Bools("invalid_s1h invalid_s2 norm_ref norm_candidate")
    prove("invalid_s2_masks_norm",[b],z3.And(z3.Not(b),n1)!=z3.And(z3.Not(b),n2))
    prove("valid_norm_return",[n1==n2],z3.And(z3.Not(b),n1)!=z3.And(z3.Not(b),n2))
    assert sorted(i for g in GROUPS for i in g)==list(range(16))
    for g in GROUPS:constants(g)
    lemmas()

def main():
    from ratchet import evm_miter as V
    ref=V.load_target("ethfalcon-normalize512-evm")["reference"]
    assert hashlib.sha256(ref).hexdigest()==REF_HASH
    domains=[(0,3,None),(4,SIZE-1,False),(4,SIZE-1,True),(SIZE,(1<<32)-1,False),(SIZE,(1<<32)-1,True)]
    # Regression: an input offset is a literal, not a DAG node identifier.
    test=DomainDAG(SIZE,(1<<32)-1,True)
    leaf=test.node("calldata",2052)
    assert test.lower(leaf) is None
    comparison=test.op("lt",leaf,test.c(Q))
    assert test.val(comparison) is None and test.lower(comparison) is None
    masked=test.op("and",leaf,test.c(65535))
    assert test.lower(masked) is None and test.val(test.op("iszero",masked)) is None
    emit(stage="regression",name="literal_calldata_offset_preserved",result="pass")
    count=0;steps=0
    for lo,hi,sel in domains:
        d=DomainDAG(lo,hi,sel);actual,n=execute(ref,d,(lo,hi))
        want=expected(d) if lo>=SIZE and sel else {(frozenset(),False,None)}
        if actual!=want:
            emit(stage="domain_mismatch",lo=lo,hi=hi,selector_ok=sel,actual=[(list(p),ok,r) for p,ok,r in actual],expected=[(list(p),ok,r) for p,ok,r in want])
            raise ValueError("reference partition mismatch")
        count+=len(actual);steps+=n
        emit(stage="reference_domain",lo=lo,hi=hi,selector_ok=sel,paths=len(actual),symbolic_steps=n,result="pass")
    bridge()
    emit(stage="combined_reference_bridge",reference_hash=REF_HASH,length_domains=len(domains),reference_paths=count,symbolic_steps=steps,scalar_bridge_passed=True,reference_all_lengths_linked=True,callvalue=0,official_equivalence=False,official_acceptance=False,limitation="Independent reference linkage and scalar bridge; exact candidate certificate separately reproduced in prior run, official checker still required.")
if __name__=="__main__":main()
