"""Independent compiled-reference linkage for Falcon, fixed ABI length.

Executes the pinned reference runtime symbolically at exactly 3076 bytes,
zero callvalue and correct selector. The 96 data words are unconstrained.
All three feasible semantic branches must match the scalar source model.
This is NOT the complete arbitrary-length theorem or an official verdict.
"""
import hashlib,json,sys
from collections import deque
from pathlib import Path
from falcon_sparse_composition import DAG,emit,Q,BOUND,MASK

REF_HASH="ee5bf43e8be8b0cb35d748a9b9d5fe4d48fdf477afb30b81e9d52209a3d945ef"
SIZE=3076
LANES=sum(65535<<(32*i) for i in range(8))
BIAS=sum((65536-Q)<<(32*i) for i in range(8))
CARRY=sum(65536<<(32*i) for i in range(8))

class RefDAG(DAG):
    def boolean(self,i):
        k=self.nodes[i]
        if k[0] in ("lt","eq","iszero"):return True
        if k[0]=="c":return k[1] in (0,1)
        if k[0] in ("and","or"):return all(self.boolean(x) for x in k[1:])
        return False
    def op(self,name,*args):
        if name=="addmod":
            a,b,n=args
            vals=[self.val(x) for x in args]
            if all(x is not None for x in vals):
                x,y,m=vals;return self.c((x+y)%m if m else 0)
            return self.node(name,*sorted((a,b)),n)
        if name=="slt":
            a,b=[self.val(x) for x in args]
            if a is None or b is None:raise ValueError("symbolic signed comparison")
            signed=lambda v:v-(1<<256) if v>>255 else v
            return self.c(int(signed(a)<signed(b)))
        if name=="iszero":
            k=self.nodes[args[0]]
            if k[0]=="iszero" and self.boolean(k[1]):return k[1]
        return super().op(name,*args)

def execute(code,D,domain=None):
    jumpdests=set();p=0
    while p<len(code):
        o=code[p]
        if o==0x5b:jumpdests.add(p)
        p+=1+(o-0x5f if 0x60<=o<=0x7f else 0)
    def const(x):
        v=D.val(x)
        if v is None:raise ValueError("symbolic address or length")
        return v
    def load(off):
        if off==0:return D.node('selector_word') if domain else D.c(0x254db0af<<224)
        if domain is None and off>=SIZE:return D.c(0)
        if off>=4 and (off-4)%32==0 and off+32<=SIZE and (domain is None or domain[0]>=SIZE):return D.node("calldata",off)
        raise ValueError("unsupported calldata offset "+str(off))
    work=deque([(0,[],{},frozenset())]);out=set();steps=0
    binary={1:"add",2:"mul",3:"sub",16:"lt",17:"gt",18:"slt",20:"eq",22:"and",23:"or",24:"xor",27:"shl",28:"shr"}
    unary={21:"iszero",25:"not"}
    while work:
        pc,st,mem,path=work.popleft()
        while True:
            steps+=1
            if steps>500000 or not 0<=pc<len(code) or len(st)>1024:raise ValueError("execution limit")
            op=code[pc];pc+=1
            if 0x5f<=op<=0x7f:
                n=op-0x5f;st.append(D.c(int.from_bytes(code[pc:pc+n],"big")));pc+=n
            elif 0x80<=op<=0x8f:st.append(st[-(op-0x7f)])
            elif 0x90<=op<=0x9f:
                n=op-0x8f;st[-1],st[-1-n]=st[-1-n],st[-1]
            elif op in binary:
                a,b=st.pop(),st.pop();st.append(D.op(binary[op],a,b))
            elif op in unary:st.append(D.op(unary[op],st.pop()))
            elif op==8:
                a,b,n=st.pop(),st.pop(),st.pop();st.append(D.op("addmod",a,b,n))
            elif op==0x50:st.pop()
            elif op==0x34:st.append(D.c(0))
            elif op==0x36:st.append(D.node('calldatasize') if domain else D.c(SIZE))
            elif op==0x35:st.append(load(const(st.pop())))
            elif op==0x37:
                dst,src_id,n=const(st.pop()),st.pop(),const(st.pop())
                if dst%32 or n%32 or n>65536:raise ValueError("unaligned/big copy")
                # Copy starting exactly at calldata length is zero-filled for every length.
                if domain and src_id==D.node('calldatasize'):
                    for j in range(0,n,32):mem[dst+j]=D.c(0)
                else:
                    src=const(src_id)
                    for j in range(0,n,32):mem[dst+j]=load(src+j)
            elif op==0x52:
                addr=const(st.pop());v=st.pop()
                if addr%32:raise ValueError("unaligned memory write")
                mem[addr]=v
            elif op==0x51:
                addr=const(st.pop())
                if addr%32:raise ValueError("unaligned memory read")
                st.append(mem.get(addr,D.c(0)))
            elif op in (0x56,0x57):
                dest=const(st.pop())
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
                off,n=const(st.pop()),const(st.pop())
                if op==0xfd:out.add((path,False,None))
                else:
                    if n!=32 or off%32:raise ValueError("unexpected return")
                    out.add((path,True,mem.get(off,D.c(0))))
                break
            else:raise ValueError("unsupported opcode %02x at %d"%(op,pc-1))
    return out,steps

def expected(D):
    C,O=D.c,D.op
    ss=[D.node("calldata",4+32*i) for i in range(32)]
    bb=[D.node("calldata",1028+32*i) for i in range(32)]
    hh=[D.node("calldata",2052+32*i) for i in range(32)]
    def range_bad(words):
        bad=C(0)
        for w in words:
            even=O("add",O("and",w,C(LANES)),C(BIAS))
            odd=O("add",O("and",O("shr",C(16),w),C(LANES)),C(BIAS))
            bad=O("or",bad,O("or",even,odd))
        return O("and",bad,C(CARRY))
    def lane(w,j):return O("and",O("shr",C(16*j),w),C(65535))
    def square(x):
        cond=O("gt",x,C(6144))
        m=O("add",O("mul",cond,O("sub",C(Q),x)),O("mul",O("sub",C(1),cond),x))
        return O("mul",m,m)
    total,bad2=C(0),C(0)
    for s,h in zip(ss,hh):
        for j in range(16):
            d=O("addmod",lane(h,j),O("sub",C(Q),lane(s,j)),C(Q))
            total=O("add",total,square(d))
    for b in bb:
        for j in range(16):
            x=lane(b,j)
            bad2=O("or",bad2,O("iszero",O("lt",x,C(Q))))
            total=O("add",total,square(x))
    ret=O("and",O("iszero",bad2),O("iszero",O("gt",total,C(BOUND))))
    s,h=range_bad(ss),range_bad(hh)
    return {(frozenset({(s,True)}),False,None),
            (frozenset({(s,False),(h,True)}),False,None),
            (frozenset({(s,False),(h,False)}),True,ret)}
def main():
    from ratchet import evm_miter as V
    ref=V.load_target("ethfalcon-normalize512-evm")["reference"]
    assert hashlib.sha256(ref).hexdigest()==REF_HASH
    d=RefDAG();actual,steps=execute(ref,d);want=expected(d)
    def desc(n,depth=2):
        if n is None:return None
        k=d.nodes[n]
        if k[0] in ("c","calldata"):return [n,*k]
        if depth==0:return [n,k[0],len(k)-1]
        return [n,k[0],*[desc(x,depth-1) for x in k[1:5]],"arity="+str(len(k)-1)]
    if actual!=want:
        for tag,rows in (("actual",actual),("expected",want)):
            for p,ok,r in rows:emit(stage="reference_debug",side=tag,path=[(desc(x),v) for x,v in sorted(p)],ok=ok,ret=desc(r,3))
        raise ValueError("reference expression linkage differs")
    emit(stage="compiled_reference_link",sha256=REF_HASH,calldata_bytes=SIZE,callvalue=0,selector="254db0af",unconstrained_data_words=96,paths=len(actual),symbolic_steps=steps,dag_nodes=len(d.nodes),compiled_reference_matches_scalar_model=True,arbitrary_length_proof=False,official_equivalence=False,official_acceptance=False)
if __name__=="__main__":main()
