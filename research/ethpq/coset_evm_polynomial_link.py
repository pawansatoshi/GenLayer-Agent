"""Independent exact-bytecode kernel certificate. Never an official verdict.

The audited straight-line instruction semantics are restricted to operations
needed by this kernel. Unknown instructions or unsupported carry geometry
fail closed. The caller ABI and whole-program theorem remain separate.
"""
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

from ratchet import evm_disasm as D, evm_miter as V, symbolic_evm as S
import z3

EXPECTED = "8c50b8d36f30bd7d0ad1abff5917545d3e5e689e983a61aed01e216d308c757a"
WORD = (1 << 256)-1
M = (1 << 64)-1
LANES = M | (M << 128)
PARITY = sum(1 << i for i in range(0,256,4))

# A word maps each bit to a GF(2) polynomial (set of monomials).
# The constant monomial is (); variables are singleton tuples.
def variables(indices, offset=0, shift=0):
    return {i+shift: frozenset({(i+offset,)}) for i in indices}

def word(n):
    if isinstance(n,int):
        return {i:frozenset({()}) for i in range(256) if n>>i&1}
    if isinstance(n,dict):
        return n
    raise ValueError("Unprojected integer product")

def xor(a,b):
    a,b=word(a),word(b)
    return {i:p for i in a.keys()|b.keys() if (p:=a.get(i,frozenset())^b.get(i,frozenset()))}

def shift(a,n):
    return {i+n:p for i,p in word(a).items() if 0<=i+n<256}

def mask(a,n):
    return {i:p for i,p in word(a).items() if n>>i&1}

class Pending:
    def __init__(self,poly):
        self.poly=poly

def product(a,b):
    a,b=word(a),word(b)
    if any(len(m)!=1 for p in (*a.values(),*b.values()) for m in p):
        raise ValueError("Expected homogeneous linear input bits")
    counts=Counter(i+j for i in a for j in b)
    if not counts or max(counts)>=256:
        raise ValueError("Empty or truncated product not in certified geometry")
    out={}
    for i,p in a.items():
        for j,q in b.items():
            k=i+j
            term=frozenset(tuple(sorted(set(x+y))) for x in p for y in q)
            # Input sides are disjoint, so no duplicate monomials in a bit product.
            if len(term)!=len(p)*len(q):
                raise ValueError("Unexpected overlapping input variables")
            out[k]=out.get(k,frozenset())^term
    out={k:v for k,v in out.items() if v}
    peak=max(counts.values())
    if peak==1:
        return out,("carry_free",peak)
    if peak<=15 and all(k%4==0 for k in counts):
        # Each radix-16 coefficient counts <=15 Boolean products, even
        # when individual input bits are XORs of multiple variables.
        return Pending(out),("radix16",peak)
    raise ValueError("Unsupported integer carry geometry")

def symbolic_block(block,layout,retpc,omit_correction=False):
    values={"a":variables(range(64)),
            "B":variables(range(64),256,64)|variables(range(128,192),256,64),
            "ret":retpc}
    st=[values[k] for k in layout]
    mul=[]
    for pc,op,imm in block:
        if op==0x5b: continue
        if 0x5f<=op<=0x7f: st.append(imm or 0);continue
        if 0x80<=op<=0x8f: st.append(st[-(op-0x7f)]);continue
        if 0x90<=op<=0x9f:
            n=op-0x8f;st[-1],st[-1-n]=st[-1-n],st[-1];continue
        if op==0x50: st.pop();continue
        if op==0x56:
            if st.pop()!=retpc or len(st)!=1: raise ValueError("Unexpected return stack")
            return word(st[0]),mul
        a,b=st.pop(),st.pop()
        if op==0x02:
            v,geometry=product(a,b)
            mul.append({"pc":pc,"geometry":geometry[0],"max_coefficient":geometry[1]})
            if omit_correction and geometry[0]=="carry_free":v={}
            st.append(v)
        elif op==0x16:
            if isinstance(b,int):a,b=b,a
            if not isinstance(a,int): raise ValueError("Nonconstant AND")
            if isinstance(b,Pending):
                if a & ~PARITY: raise ValueError("Non-parity projection of integer product")
                b=b.poly
            st.append(mask(b,a))
        elif op==0x18: st.append(xor(a,b))
        elif op in (0x1b,0x1c):
            if not isinstance(a,int): raise ValueError("Variable shift")
            st.append(shift(b,a if op==0x1b else -a))
        elif op==0x17:
            if word(a).keys()&word(b).keys():raise ValueError("Overlapping OR")
            st.append(xor(a,b))
        else: raise ValueError("Unsupported opcode %s at %d"%(D.name(op),pc))
    raise ValueError("Missing kernel return")

def reference():
    out={}
    for i in range(64):
        for j in (*range(64),*range(128,192)):
            out.setdefault(i+j,set()).add((i,256+j))
    return {i:frozenset(p) for i,p in out.items()}

def size(p): return sum(map(len,p.values()))

def identify(code):
    ins,dests=D.disassemble(code)
    ref=reference()
    matches=[]
    for i,(pc,op,_) in enumerate(ins):
        if op!=0x5b:continue
        block=[ins[i]]
        for row in ins[i+1:]:
            if row[1] in (0x5b,0x57,0xf3,0xfd,0x00,0xfe):break
            block.append(row)
            if row[1]==0x56:break
        if block[-1][1]!=0x56 or sum(o==0x02 for _,o,_ in block)!=13:continue
        retpc=min(dests-{pc})
        for layout in itertools.permutations(("ret","a","B")):
            try:
                out,mul=symbolic_block(block,layout,retpc)
                if out!=ref:continue
                negative,_=symbolic_block(block,layout,retpc,True)
                if size(xor(negative,ref))!=512:continue
                if Counter(x["geometry"] for x in mul)!={"radix16":9,"carry_free":4}:continue
                matches.append((block,layout,retpc,mul))
            except (ValueError,IndexError,TypeError):continue
    if len(matches)!=1:raise ValueError("Expected unique independently certified kernel, found %d"%len(matches))
    return matches[0]

def trace_corpus(code,loaded,entry,layout):
    limits=V.target_limits(loaded["target"])
    counts=[]
    for cd in loaded["valid"]:
        class Trace(S.Machine):
            pending=None
            calls=0
            def jump(self,st,dest):
                dest=super().jump(st,dest)
                if dest==entry:
                    if self.pending is not None or len(st.stack)<3:raise ValueError("Unexpected nested kernel")
                    v=dict(zip(layout,st.stack[-3:]))
                    a,B,ret=v["a"],v["B"],v["ret"]
                    b=B>>64
                    if a&~M or B&((1<<64)-1) or b&~LANES:raise ValueError("Noncanonical concrete kernel arguments")
                    expected=0
                    for i in range(64):
                        if a>>i&1:expected^=b<<i
                    self.pending=(ret,list(st.stack[:-3]),expected&WORD)
                elif self.pending is not None:
                    ret,prefix,expected=self.pending
                    if dest!=ret or st.stack!=prefix+[expected]:raise ValueError("Kernel return mismatch")
                    self.pending=None
                    self.calls+=1
                return dest
        t=Trace(code,S.Shared(S.Calldata(cd)),"kernel_trace",limits)
        outcomes=t.run()
        if len(outcomes)!=1 or not outcomes[0].ok or t.pending is not None or t.calls!=12:
            raise ValueError("Unexpected concrete valid-corpus call count/outcome")
        counts.append(t.calls)
    return {"valid_vectors":len(counts),"calls":sum(counts),"calls_per_vector":sorted(set(counts))}

def exact_symbolic_expression(code,loaded,entry,layout,retpc):
    a=z3.ZeroExt(192,z3.BitVec("kernel_a",64))
    B=z3.Concat(z3.BitVec("kernel_b_hi",64),z3.BitVecVal(0,64),z3.BitVec("kernel_b_lo",64),z3.BitVecVal(0,64))
    values={"a":a,"B":B,"ret":retpc}
    machine=S.Machine(code,S.Shared(S.Calldata()),"isolated_kernel",V.target_limits(loaded["target"]))
    machine.cut=(retpc,1)
    start=S.State(entry,[values[k] for k in layout],{},0,[],0,0)
    outcomes=machine.run(start)
    if len(outcomes)!=1 or outcomes[0].reason!="cut" or len(outcomes[0].state.stack)!=1:
        raise ValueError("Pinned symbolic engine did not reach expected return boundary")
    expr=outcomes[0].state.stack[0]
    if not z3.is_bv(expr) or expr.size()!=256:raise ValueError("Unexpected symbolic output")
    stack=[expr];seen=set()
    while stack:
        e=stack.pop()
        if e.get_id() in seen:continue
        seen.add(e.get_id());stack.extend(e.children())
    return {"output_bits":expr.size(),"dag_nodes":len(seen),"expression_sha256":hashlib.sha256(expr.sexpr().encode()).hexdigest()}

def main():
    root=Path("/input")
    artifact=json.loads((root/"baseline.json").read_text())
    prefix,old=artifact["source"].split("function pcl(a, B) -> acc {",1)
    _,suffix=old.split("}",1)
    source=prefix+(root/"sparse.yul").read_text()+suffix
    start=source.index("function clmulScalar(a, B) -> z {")
    opening=source.index("{",start)
    depth=1;end=opening+1
    while depth:
        depth+=(source[end]=="{")-(source[end]=="}");end+=1
    source=source[:start]+"function clmulScalar(a, B) -> z { z := pcl(a, shl(64,B)) }"+source[end:]
    code=V.compile_source(source,artifact["compiler"])
    digest=hashlib.sha256(code).hexdigest()
    if digest!=EXPECTED or len(code)!=959:raise ValueError("Historical candidate identity mismatch: "+digest)
    block,layout,retpc,mul=identify(code)
    entry=block[0][0]
    print(json.dumps({"stage":"exact_bytecode_kernel_certificate","bytecode_sha256":digest,
                      "kernel_pc":entry,"last_pc":block[-1][0],"instruction_count":len(block),
                      "entry_stack_bottom_to_top":layout,"mul_instructions":mul,
                      "reference_monomials":8192,"residual_monomials":0,
                      "negative_control_residual_monomials":512,
                      "official_equivalence":False},sort_keys=True),flush=True)
    loaded=V.load_target(artifact["target"])
    print(json.dumps({"stage":"pinned_symbolic_expression","result":exact_symbolic_expression(code,loaded,entry,layout,retpc),
                      "official_equivalence":False},sort_keys=True),flush=True)
    print(json.dumps({"stage":"concrete_callsite_trace","result":trace_corpus(code,loaded,entry,layout),
                      "official_equivalence":False},sort_keys=True),flush=True)
    print(json.dumps({"stage":"final","kernel_certificate":"passed","whole_program_proof":"not_proved",
                      "bytecode_sha256":digest,"official_equivalence":False},sort_keys=True),flush=True)

if __name__=="__main__":main()
