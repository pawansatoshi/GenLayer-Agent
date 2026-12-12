"""Independent compositional certificate for exact Falcon 47650-gas runtime.

Does not modify the official checker or grant eligibility. Fail closed on
unknown opcodes, symbolic memory/jump addresses, divergent expression DAGs,
changed bytecode, or unproved scalar identities. No transactions.
"""
import hashlib
import json
import sys
from pathlib import Path
from collections import deque
from falcon_sparse_square_screen import GROUPS, constants, TARGET

HASH="847d3ffd86ed75d97e296ae9e07f98e3f611011be45c1f78236214d215c6c51b"
MASK=(1<<256)-1
Q=12289
MAX=6144
BOUND=34034726
def rep(x):return sum(x<<(16*i) for i in range(16))
G,L,P=rep(32768),rep(32767),rep(Q)
BIAS,CENT=rep(32768-Q),rep(32768-6145)

def emit(**kw):print(json.dumps(kw,sort_keys=True),flush=True)

def lemmas():
    import z3
    x,h,s=z3.BitVecs("x h s",16)
    q,g,l=z3.BitVecVal(Q,16),z3.BitVecVal(32768,16),z3.BitVecVal(32767,16)
    def prove(label,assumptions,a,b):
        solver=z3.Solver();solver.set(timeout=10000)
        solver.add(*assumptions,a!=b)
        result=solver.check()
        if result!=z3.unsat:raise ValueError(label+": "+str(result))
        emit(stage="lemma",name=label,result="unsat")
    a,b=z3.BitVecs("cmp_a cmp_b",256)
    prove("unsigned_gt_lt_operand_reversal",[],z3.UGT(a,b),z3.ULT(b,a))
    prove("strict_bound_equality_rejected",[],z3.UGT(a,a),z3.BoolVal(False))
    dd=DAG();u,v=dd.node("u"),dd.node("v")
    assert dd.op("gt",u,v)==dd.op("lt",v,u)
    assert dd.op("gt",u,v)!=dd.op("lt",u,v)
    prove("raw_range",[],((x|((x&l)+20479))&g)!=0,z3.UGE(x,q))
    d=(h|g)-s
    got=(d+z3.LShR((~d)&g,15)*q)&l
    want=z3.If(z3.UGE(h,s),h-s,h+q-s)
    prove("canonical_difference",[z3.ULT(h,q),z3.ULT(s,q)],got,want)
    m=z3.LShR((x+26623)&g,15)*l
    prove("centered_magnitude",[z3.ULT(x,q)],x^(m&(x^(q-x))),z3.If(z3.UGT(x,6144),q-x,x))
    # Independent integer bounds lift these 16-bit identities to a
    # 256-bit packed word without inter-lane carry/borrow on valid inputs.
    assert 32767+20479<65536
    assert 0<=32768-(Q-1) and 32768+Q-1<65536
    assert 32768-(Q-1)+Q<65536 and 32768+Q-1<65536
    assert Q-1+26623<65536 and Q-1<Q
    assert Q<65536 and 32767<65536
    assert sorted(i for group in GROUPS for i in group)==list(range(16))
    for group in GROUPS:
        constants(group) # checks every diagonal and worst-case lower carry
    try:constants((0,2,4))
    except ValueError:pass
    else:raise ValueError("overlapping diagonal negative control")
    assert MAX**2<1<<26 and 1024*MAX**2<1<<256
    assert 0<BOUND<1024*MAX**2
    emit(stage="lemma",name="packed_lift_sparse_diagonals_and_sum",groups=len(GROUPS),
         terms=1024,max_sum=1024*MAX**2,result="integer_bounds_pass")

class DAG:
    def __init__(self):self.nodes=[];self.ids={}
    def node(self,name,*args):
        k=(name,*args)
        if k not in self.ids:self.ids[k]=len(self.nodes);self.nodes.append(k)
        return self.ids[k]
    def c(self,v):return self.node("c",v&MASK)
    def val(self,i):
        a=self.nodes[i];return a[1] if a[0]=="c" else None
    def op(self,name,*args):
        # EVM GT(a,b) and LT(b,a) are identical unsigned predicates.
        # Preserve strict inequality, operand order and full 256-bit width.
        if name=="gt":name,args="lt",(args[1],args[0])
        vals=[self.val(a) for a in args]
        if all(v is not None for v in vals):
            a=vals[0];b=vals[1] if len(vals)>1 else None
            if name=="add":v=a+b
            elif name=="mul":v=a*b
            elif name=="sub":v=a-b
            elif name=="and":v=a&b
            elif name=="or":v=a|b
            elif name=="xor":v=a^b
            elif name=="not":v=~a
            elif name=="shr":v=b>>a if a<256 else 0
            elif name=="shl":v=b<<a if a<256 else 0
            elif name=="lt":v=int(a<b)
            elif name=="gt":v=int(a>b)
            elif name=="eq":v=int(a==b)
            elif name=="iszero":v=int(a==0)
            else:raise ValueError("constant operation "+name)
            return self.c(v)
        if name in ("add","or","and","xor","mul"):
            # Canonicalize commutative expressions and associative sums/flags.
            terms=[]
            for a in args:
                k=self.nodes[a]
                if k[0]==name and name in ("add","or","and","xor"):terms.extend(k[1:])
                else:terms.append(a)
            neutral=1 if name=="mul" else MASK if name=="and" else 0
            terms=[a for a in terms if self.val(a)!=neutral]
            if not terms:return self.c(neutral)
            if len(terms)==1:return terms[0]
            return self.node(name,*sorted(terms))
        if name in ("shr","shl") and vals[0]==0:return args[1]
        if name=="eq":return self.node(name,*sorted(args))
        return self.node(name,*args)
    def cond(self,i):
        # A JUMPI tests nonzero; collapse chains of ISZERO to polarity.
        truth=True
        while self.nodes[i][0]=="iszero":truth=not truth;i=self.nodes[i][1]
        return i,truth

def execute(code,D):
    """Restricted, exact stack semantics for this compiler-generated runtime.
    Calldata size, value and words are symbolic; offsets and jumps must be
    concrete. Overapproximate selector word independence, never assume validity.
    """
    jumpdests=set();i=0
    while i<len(code):
        op=code[i]
        if op==0x5b:jumpdests.add(i)
        i+=1+(op-0x5f if 0x60<=op<=0x7f else 0)
    work=deque([(0,[],{},frozenset())]);out=[];steps=0
    binary={1:"add",2:"mul",3:"sub",16:"lt",17:"gt",20:"eq",22:"and",23:"or",24:"xor",27:"shl",28:"shr"}
    unary={21:"iszero",25:"not"}
    def concrete(v):
        n=D.val(v)
        if n is None:raise ValueError("symbolic address")
        return n
    while work:
        pc,st,mem,path=work.popleft()
        while True:
            steps+=1
            if steps>150000 or not 0<=pc<len(code) or len(st)>1024:raise ValueError("execution bound")
            op=code[pc];pc+=1
            if 0x5f<=op<=0x7f:
                n=op-0x5f;st.append(D.c(int.from_bytes(code[pc:pc+n],"big")));pc+=n
            elif 0x80<=op<=0x8f:st.append(st[-(op-0x7f)])
            elif 0x90<=op<=0x9f:
                n=op-0x8f;st[-1],st[-1-n]=st[-1-n],st[-1]
            elif op in binary:
                a,b=st.pop(),st.pop();st.append(D.op(binary[op],a,b))
            elif op in unary:st.append(D.op(unary[op],st.pop()))
            elif op==0x50:st.pop()
            elif op==0x34:st.append(D.node("callvalue"))
            elif op==0x36:st.append(D.node("calldatasize"))
            elif op==0x35:
                addr=concrete(st.pop());st.append(D.node("calldata",addr))
            elif op==0x52:
                addr=concrete(st.pop());v=st.pop()
                if addr%32:raise ValueError("unaligned memory")
                mem[addr]=v
            elif op==0x51:
                addr=concrete(st.pop())
                if addr%32:raise ValueError("unaligned memory")
                st.append(mem.get(addr,D.c(0)))
            elif op in (0x56,0x57):
                dest=concrete(st.pop())
                if dest not in jumpdests:raise ValueError("invalid jump")
                if op==0x56:pc=dest;continue
                test=st.pop();v=D.val(test)
                if v is not None:
                    if v:pc=dest
                    continue
                atom,truth=D.cond(test)
                for taken,target in ((True,dest),(False,pc)):
                    flag=truth if taken else not truth
                    if (atom,not flag) not in path:
                        work.append((target,st.copy(),mem.copy(),path|{(atom,flag)}))
                break
            elif op==0x5b:pass
            elif op in (0xf3,0xfd):
                off,n=concrete(st.pop()),concrete(st.pop())
                if (off,n) not in ((0,0),(0,32)):raise ValueError("unexpected return shape")
                out.append((path,op==0xf3,n,mem.get(0,D.c(0)) if n else None));break
            else:raise ValueError("unsupported opcode %02x at %d"%(op,pc-1))
    return set(out),steps

def expected(D):
    C,O=D.c,D.op
    def bad(w):return O("and",O("or",w,O("add",O("and",w,C(L)),C(BIAS))),C(G))
    def mag(w):
        m=O("mul",O("shr",C(15),O("and",O("add",w,C(CENT)),C(G))),C(32767))
        return O("xor",w,O("and",m,O("xor",w,O("sub",C(P),w))))
    def square(w):
        out=C(0)
        for group in GROUPS:
            a,_,_,_=constants(group)
            x=O("and",O("shr",C(16*group[0]),w),C(a))
            p=O("mul",x,x)
            if len(group)==1:out=O("add",out,p)
            else:
                for j in group:out=O("add",out,O("and",O("shr",C(32*(j-group[0])),p),C((1<<26)-1)))
        return out
    guard=O("or",D.node("callvalue"),O("or",O("lt",D.node("calldatasize"),C(3076)),O("xor",O("shr",C(224),D.node("calldata",0)),C(0x254db0af))))
    invalid,s2,total=C(0),C(0),C(0)
    for i in range(32):
        s,b,h=(D.node("calldata",4+32*i+off) for off in (0,1024,2048))
        invalid=O("or",invalid,O("or",bad(s),bad(h)))
        s2=O("or",s2,bad(b))
        d=O("sub",O("or",h,C(G)),s)
        d=O("and",O("add",d,O("mul",O("shr",C(15),O("and",O("not",d),C(G))),C(Q))),C(L))
        total=O("add",total,O("add",square(mag(d)),square(mag(O("and",b,C(L))))))
    ret=O("and",O("iszero",s2),O("iszero",O("gt",total,C(BOUND))))
    return {(frozenset({(guard,True)}),False,0,None),
            (frozenset({(guard,False),(invalid,True)}),False,0,None),
            (frozenset({(guard,False),(invalid,False)}),True,32,ret)}

def main(path):
    from ratchet import evm_miter as V
    req=json.loads(path.read_text())
    source=req["source"]
    if hashlib.sha256(source.encode()).hexdigest()!=req["source_sha256"]:raise ValueError("source hash")
    code=V.compile_source(source,req["compiler"])
    if len(code)!=807 or hashlib.sha256(code).hexdigest()!=HASH:raise ValueError("historical runtime mismatch")
    emit(stage="runtime",sha256=HASH,runtime_bytes=len(code))
    lemmas()
    d=DAG();actual,steps=execute(code,d);want=expected(d)
    if actual!=want:
        emit(stage="dag_mismatch",actual_paths=len(actual),expected_paths=len(want),
             actual_summary=[(len(p),ok,n,v) for p,ok,n,v in actual],
             expected_summary=[(len(p),ok,n,v) for p,ok,n,v in want])
        def describe(i,depth=2):
            if i is None:return None
            k=d.nodes[i]
            if k[0] in ("c","calldata","callvalue","calldatasize"):return [i,*k]
            if depth==0:return [i,k[0],len(k)-1]
            return [i,k[0],*[describe(j,depth-1) for j in k[1:8]],"arity="+str(len(k)-1)]
        for label,paths in (("actual",actual),("expected",want)):
            for p,ok,n,v in paths:
                emit(stage="dag_detail",side=label,ok=ok,path=[(describe(i,2),flag) for i,flag in sorted(p)],ret=describe(v,4))
        raise ValueError("compiled symbolic DAG differs from mathematical model")
    emit(stage="final",compiled_candidate_paths=len(actual),symbolic_steps=steps,dag_nodes=len(d.nodes),
         compiled_candidate_matches_model=True,reference_source_composition=True,
         official_equivalence=False,official_acceptance=False,
         limitation="Independent proof: reference Solidity semantics reviewed at source level; no official checker verdict.")
if __name__=="__main__":main(Path(sys.argv[1]))
