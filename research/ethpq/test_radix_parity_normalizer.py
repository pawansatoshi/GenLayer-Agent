"""Research-only normalization regressions and exact-kernel diagnostic."""
import json
from collections import Counter
import z3
from radix_parity_normalizer import Normalizer
from coset_composed_equivalence import rebuild, decide, summary
from coset_evm_polynomial_link import identify, EXPECTED
from ratchet import symbolic_evm as S, evm_miter as V

def emit(**row):
    print(json.dumps({"official_equivalence":False,**row},sort_keys=True),flush=True)

def test_case(name,a,b,mask,expected):
    term=a*b if mask is None else (a*b)&mask
    normal=Normalizer()
    out=normal.rewrite(term)
    changed=not out.eq(term)
    if changed!=expected:
        raise ValueError("Unexpected rewrite decision: "+name+" "+str(normal.stats))
    if changed:
        proof=decide([term!=out],timeout=15000,rlimit=20000000)
        if proof["result"]!="unsat":
            raise ValueError("Regression proof not established: "+name+" "+str(proof))
    else:
        proof={"result":"unchanged"}
    emit(stage="regression",name=name,rewritten=changed,stats=dict(normal.stats),**proof)

def regressions():
    cases=0
    for s in (2,3,4):
        n=32
        count=min((1<<s)-1,4)
        u,v=z3.BitVecs("u%d v%d"%(s,s),n)
        sparse=sum(1<<(i*s) for i in range(count))
        parity=sum(1<<i for i in range(0,n,s))
        test_case("radix%d"%s,u&sparse,v&sparse,parity,True);cases+=1
    u,v=z3.BitVecs("x y",32)
    # Disjoint product support (one coefficient per bit).
    test_case("disjoint",u&15,v&0x11110000,None,True);cases+=1
    # A radix-4 coefficient can reach four: not safe for parity projection.
    test_case("saturation",u&0x55,v&0x55,0x55555555,False);cases+=1
    # A mask observing both parity and a higher digit bit is not equivalent.
    test_case("non_parity_mask",u&0x1111,v&0x1111,0x33333333,False);cases+=1
    # An unrestricted integer product must not become a carryless product.
    test_case("dense_product",u,v,0x55555555,False);cases+=1
    # Deliberately reject support beyond word width.
    test_case("word_width_boundary",u&0x80000000,v&2,None,False);cases+=1
    # Misaligned support, with two terms contributing to bit 1.
    test_case("misaligned",u&3,v&3,0x55555555,False);cases+=1
    # Support through XOR, concatenation and a constant right shift.
    x,y=z3.BitVecs("lo hi",16)
    a=z3.Concat(z3.BitVecVal(0,16),x&0x1111)^z3.ZeroExt(16,y&0x1111)
    b=z3.LShR((v&0x2222),1)
    test_case("structural_support",a,b,0x11111111,True);cases+=1
    a16,b16=z3.BitVecs("a16 b16",16)
    test_case("truncated_radix",a16&0x1111,b16&0x1111,0x1111,True);cases+=1
    test_case("truncated_disjoint",a16&15,b16&0x4040,None,True);cases+=1
    # Nonuniformly spaced coefficient intervals, still without overlap.
    test_case("nonuniform_intervals",u&0x409,v&9,0x2449,True);cases+=1
    test_case("nonuniform_high_digit",u&0x409,v&9,0x2459,False);cases+=1
    return cases

def main():
    n=regressions()
    emit(stage="regression_summary",passed=n)
    code,loaded=rebuild()
    block,layout,retpc,mul=identify(code)
    entry=block[0][0]
    a=z3.ZeroExt(192,z3.BitVec("kernel_a",64))
    B=z3.Concat(z3.BitVec("kernel_b_hi",64),z3.BitVecVal(0,64),
                z3.BitVec("kernel_b_lo",64),z3.BitVecVal(0,64))
    values={"a":a,"B":B,"ret":retpc}
    machine=S.Machine(code,S.Shared(S.Calldata()),"isolated_kernel",V.target_limits(loaded["target"]))
    machine.cut=(retpc,1)
    with S.unflattened():
        results=machine.run(S.State(entry,[values[k] for k in layout],{},0,[],0,0))
    if len(results)!=1 or results[0].reason!="cut" or len(results[0].state.stack)!=1:
        raise ValueError("Invalid kernel boundary")
    expr=results[0].state.stack[0]
    normal=Normalizer()
    out=normal.rewrite(expr)
    def inventory(root):
        seen=set();stack=[root];cnt=Counter()
        while stack:
            e=stack.pop()
            if e.get_id() in seen:continue
            seen.add(e.get_id())
            if z3.is_app_of(e,z3.Z3_OP_BMUL) and all(not z3.is_bv_value(c) for c in e.children()):
                cnt["symbolic_mul"]+=1
            stack.extend(e.children())
        return {"dag_nodes":len(seen),"symbolic_mul":cnt["symbolic_mul"]}
    before,after=inventory(expr),inventory(out)
    # Preserve an actionable structural diagnostic for every residual product.
    pending=[out];seen=set()
    while pending:
        e=pending.pop()
        if e.get_id() in seen:continue
        seen.add(e.get_id())
        if z3.is_app_of(e,z3.Z3_OP_BMUL) and all(not z3.is_bv_value(x) for x in e.children()):
            emit(stage="remaining_symbolic_mul",width=e.size(),arity=e.num_args(),
                 operand_support=[hex(normal.support(x)) for x in e.children()],
                 geometry=normal.geometry(e),expression=e.sexpr()[:6000])
        pending.extend(e.children())
    emit(stage="kernel_normalization",bytecode_sha256=EXPECTED,before=before,after=after,stats=dict(normal.stats))
    if not normal.stats or after["symbolic_mul"]!=0:
        emit(stage="final",regressions_passed=n,normalization="incomplete_match",official_acceptance="not_proved")
        raise SystemExit(1)
    rows=[]
    ref=summary(a,B)
    for i in range(0,256,32):
        verdict=decide([z3.Extract(i+31,i,out)!=z3.Extract(i+31,i,ref)],timeout=10000,rlimit=10000000)
        rows.append(verdict)
        emit(stage="normalized_kernel_slice",lo=i,hi=i+31,**verdict)
    passed=all(row["result"]=="unsat" for row in rows)
    emit(stage="final",regressions_passed=n,normalized_kernel_equivalence="proved" if passed else "not_proved",
         slice_results=dict(Counter(x["result"] for x in rows)),official_acceptance="not_proved")
    if not passed:raise SystemExit(1)

if __name__=="__main__":main()
