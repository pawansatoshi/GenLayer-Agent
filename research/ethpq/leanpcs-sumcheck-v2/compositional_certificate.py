"""Independent compositional certificate for the exact 19,429-gas artifact.

MIT. The official verifier is not modified. A restricted EVM interpreter
proves both multiplication subroutines by polynomial identity, then a
separate symbolic experiment checks the enclosing verifier using a shared
abstract field function. All unknown/unsupported cases fail closed.
"""
import hashlib
import itertools
import json
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paired_residue import M128,W,P,PAR,TARGET,DESCRIPTOR,RAW_HASH,oracle,prep,emit
from direct_sparse_exact import EXPECTED
from hybrid_diagonal import make_source

EMPTY=frozenset()
ONE=frozenset({()})
RET=0xdeadbeef
class Pending:
    # Only parity bits are certified; XOR and parity masking are legal.
    def __init__(self,p): self.p=p

def word(x):
    if isinstance(x,int):
        return {i:ONE for i in range(256) if x>>i&1}
    if isinstance(x,dict): return x
    raise ValueError("Unprojected product")

def vars128(offset):
    return {i:frozenset({(offset+i,)}) for i in range(128)}

def parity(x):
    return {i:v for i,v in word(x).items() if i%4==0}

def xpoly(a,b):
    return {i:p for i in a.keys()|b.keys() if (p:=a.get(i,EMPTY)^b.get(i,EMPTY))}

def xor(a,b):
    if isinstance(a,int) and isinstance(b,int):return a^b
    if isinstance(a,Pending) or isinstance(b,Pending):
        return Pending(xpoly(a.p if isinstance(a,Pending) else parity(a),b.p if isinstance(b,Pending) else parity(b)))
    return xpoly(word(a),word(b))

def shift(a,n):
    if isinstance(a,int):return ((a<<n)&W) if 0<=n<256 else (a>>(-n) if -256<n<0 else 0)
    return {i+n:p for i,p in word(a).items() if 0<=i+n<256}

def monmul(p,q):
    out=set()
    for x in p:
        for y in q:
            z=tuple(sorted(set(x+y)))
            if z in out:out.remove(z)
            else:out.add(z)
    return frozenset(out)

def band(a,b):
    if isinstance(a,int) and isinstance(b,int):return a&b
    if isinstance(a,Pending) or isinstance(b,Pending):
        if isinstance(b,Pending):a,b=b,a
        if not isinstance(b,int) or b&~PAR:raise ValueError("Invalid parity projection")
        return {i:p for i,p in a.p.items() if b>>i&1}
    if isinstance(b,int):a,b=b,a
    if isinstance(a,int):return {i:p for i,p in word(b).items() if a>>i&1}
    a,b=word(a),word(b)
    return {i:p for i in a.keys()&b.keys() if (p:=monmul(a[i],b[i]))}

def bor(a,b):
    if isinstance(a,int) and isinstance(b,int):return a|b
    return xor(xor(a,b),band(a,b))

def product(a,b):
    if isinstance(a,int) and isinstance(b,int):return (a*b)&W,("constant",0)
    a,b=word(a),word(b)
    if any(len(m)!=1 for p in (*a.values(),*b.values()) for m in p):
        raise ValueError("Nonlinear integer operands")
    counts=Counter(i+j for i in a for j in b if i+j<256)
    peak=max(counts.values(),default=0)
    # No coefficient may carry into retained bits. A word product can
    # discard bits >=256 because EVM MUL is modulo 2^256.
    sparse=peak<=15 and all(i%4==0 for i in counts)
    if peak>1 and not sparse:raise ValueError("Unsupported carry geometry")
    out={}
    for i,p in a.items():
        for j,q in b.items():
            if i+j<256:out[i+j]=out.get(i+j,EMPTY)^monmul(p,q)
    out={i:p for i,p in out.items() if p}
    return (Pending(out),("radix16",peak)) if peak>1 else (out,("carry_free",peak))

def signext(a,b):
    if not isinstance(a,int):raise ValueError("Symbolic signextend index")
    if a>=32:return b
    bit=8*a+7
    if isinstance(b,int):
        return b| (W^((1<<(bit+1))-1)) if b>>bit&1 else b&((1<<(bit+1))-1)
    b=word(b)
    p=b.get(bit,EMPTY)
    return {**{i:v for i,v in b.items() if i<=bit},**({i:p for i in range(bit+1,256)} if p else {})}

def execute(ins,dests,entry,stack,mutate=False):
    at={pc:i for i,(pc,_,_) in enumerate(ins)}
    st=list(stack);pc=entry;steps=0;visited=set();muls=[]
    while steps<20000:
        steps+=1
        visited.add(pc)
        i=at[pc];_,op,imm=ins[i]
        nxt=ins[i+1][0] if i+1<len(ins) else -1
        if op==0x5b:pass
        elif 0x5f<=op<=0x7f:st.append(imm or 0)
        elif 0x80<=op<=0x8f:st.append(st[-(op-0x7f)])
        elif 0x90<=op<=0x9f:
            n=op-0x8f;st[-1],st[-1-n]=st[-1-n],st[-1]
        elif op==0x50:st.pop()
        elif op in (0x56,0x57):
            dest=st.pop()
            cond=st.pop() if op==0x57 else 1
            if not isinstance(dest,int) or not isinstance(cond,int):raise ValueError("Symbolic control flow")
            if cond:
                if dest==RET:
                    if len(st)!=1:raise ValueError("Unexpected return stack")
                    return st[0],muls,visited,steps
                if dest not in dests:raise ValueError("Invalid jump")
                nxt=dest
        elif op==0x15:
            a=st.pop()
            if not isinstance(a,int):raise ValueError("Symbolic iszero")
            st.append(int(a==0))
        else:
            a,b=st.pop(),st.pop()
            if op==0x02:
                v,geom=product(a,b)
                muls.append((pc,*geom))
                if mutate and len(muls)==1:v=Pending({}) if isinstance(v,Pending) else {}
                st.append(v)
            elif op==0x16:st.append(band(a,b))
            elif op==0x17:st.append(bor(a,b))
            elif op==0x18:st.append(xor(a,b))
            elif op in (0x1b,0x1c):
                if not isinstance(a,int):raise ValueError("Symbolic shift")
                st.append(shift(b,a if op==0x1b else -a))
            elif op==0x0b:st.append(signext(a,b))
            elif op in (0x01,0x03,0x10,0x11,0x14):
                if not isinstance(a,int) or not isinstance(b,int):raise ValueError("Symbolic integer control")
                st.append({0x01:(a+b)&W,0x03:(a-b)&W,0x10:int(a<b),0x11:int(a>b),0x14:int(a==b)}[op])
            else:raise ValueError("Unsupported opcode %02x"%op)
        pc=nxt
    raise ValueError("Instruction budget")

def expected_poly():
    out={}
    for i in range(128):
        for j in range(128):
            v=oracle(1<<i,1<<j)
            while v:
                bit=(v&-v).bit_length()-1
                out.setdefault(bit,set()).add((i,128+j))
                v&=v-1
    return {i:frozenset(p) for i,p in out.items()}

def inputs(a,b,candidate):
    if candidate:
        if isinstance(a,int):v=prep(a)
        else:
            packed={**{i:p for i,p in a.items() if i<64},**{i+64:p for i,p in a.items() if i>=64}}
            v=[band(shift(packed,-i),P) for i in range(4)]
        return dict(zip(("ret","b","v0","v1","v2","v3"),[RET,b,*v]))
    return {"ret":RET,"a":a,"b":b}

def certify(code,candidate,expected):
    from ratchet import evm_disasm as D
    ins,dests=D.disassemble(code)
    # Use concrete examples only to discover the internal calling convention.
    # Acceptance of the discovered convention requires exact polynomial equality.
    examples=[(0x128f0a31899f1ef0323dce72a8b14ef1,0xc3911a95378d5e3c9801234567891ace),
              (0xb13512ca3e7ddfd3089f41e0c1f5ad88,0x872e51a4b95f7c318003456789fedcba)]
    first=inputs(*examples[0],candidate)
    matches=[]
    for entry in sorted(dests if candidate else {151}):
        for layout in itertools.permutations(first):
            try:
                x,_,_,_=execute(ins,dests,entry,[first[k] for k in layout])
                if x!=oracle(*examples[0]):continue
                second=inputs(*examples[1],candidate)
                x,_,_,_=execute(ins,dests,entry,[second[k] for k in layout])
                if x!=oracle(*examples[1]):continue
                exact=inputs(vars128(0),vars128(128),candidate)
                out,muls,visited,steps=execute(ins,dests,entry,[exact[k] for k in layout])
                if word(out)!=expected:continue
                if candidate:
                    neg,*_=execute(ins,dests,entry,[exact[k] for k in layout],True)
                    if word(neg)==expected:raise ValueError("Negative control failed")
                    if Counter(m[1] for m in muls)!={"radix16":32,"carry_free":8}:raise ValueError("Unexpected product geometry")
                matches.append((entry,layout,muls,visited,steps))
            except (ValueError,KeyError,IndexError,TypeError,OverflowError):continue
    # Reference multiplication is symmetric, so swapping a/b may yield
    # two valid layouts; the shared abstraction below is symmetric too.
    if not matches or len({x[0] for x in matches})!=1:raise ValueError("No unique certified function entry")
    entry,layout,muls,visited,steps=matches[0]
    if candidate and len(matches)!=1:raise ValueError("Ambiguous candidate calling convention")
    emit(stage="exact_field_certificate",program="candidate" if candidate else "reference",entry=entry,layout=layout,steps=steps,visited_instructions=len(visited),monomials=sum(map(len,expected.values())),residual_monomials=0,integer_products=muls,negative_control="rejected" if candidate else "not_applicable",official_equivalence=False)
    return entry,layout

def compose(code,ref,cfg,cert_c,cert_r):
    import z3
    from ratchet import symbolic_evm as S,evm_miter as V
    shared=S.Shared(S.Calldata())
    F=z3.Function("certified_commutative_field",z3.BitVecSort(128),z3.BitVecSort(128),z3.BitVecSort(128))
    limits=V.target_limits(cfg["target"])
    def decide(formulas):
        solver=z3.Solver()
        solver.set(timeout=15000,rlimit=15000000)
        solver.add(*formulas)
        result=solver.check()
        return str(result),solver.reason_unknown() if result==z3.unknown else None
    def abstract(a,b):
        a,b=z3.Extract(127,0,S.bv(a)),z3.Extract(127,0,S.bv(b))
        return z3.ZeroExt(128,z3.If(z3.ULE(a,b),F(a,b),F(b,a)))
    def run(program,cert,candidate):
        entry,layout=cert
        rows=[]
        class Composed(S.Machine):
            def jump(self,st,dest):
                dest=super().jump(st,dest)
                if dest!=entry:return dest
                n=len(layout)
                if len(st.stack)<n:raise ValueError("Call stack underflow")
                args=dict(zip(layout,st.stack[-n:]))
                ret=args["ret"];b=S.bv(args["b"])
                invalid=[(b&(W^M128))!=0]
                if candidate:
                    v=[S.bv(args[f"v{i}"]) for i in range(4)]
                    invalid += [(x&(W^P))!=0 for x in v]
                    packed=v[0]|(v[1]<<1)|(v[2]<<2)|(v[3]<<3)
                    a=(packed&((1<<64)-1))|((z3.LShR(packed,128)&((1<<64)-1))<<64)
                    # Canonical packed masks uniquely encode the two
                    # field limbs, with no residue outside their domains.
                else:
                    a=S.bv(args["a"])
                    invalid += [(a&(W^M128))!=0]
                bad=z3.simplify(z3.Or(invalid))
                result,reason=("unsat",None) if z3.is_false(bad) else decide(shared.axioms()+list(st.path)+[bad])
                emit(stage="symbolic_domain",program="candidate" if candidate else "reference",call=len(rows)+1,result=result,reason=reason)
                if result!="unsat":raise ValueError("Unproved field input domain")
                if not isinstance(ret,int) or ret not in self.jumpdests:raise ValueError("Unproved return destination")
                del st.stack[-n:]
                st.stack.append(S.simp(abstract(a,b)))
                rows.append(result)
                return ret
        outcomes=Composed(program,shared,"research_composition",limits).run()
        if len(rows)!=12 or sum(o.ok for o in outcomes)!=1:raise ValueError("Unexpected call or success path count")
        return outcomes,len(rows)
    with S.unflattened():
        r,nr=run(ref,cert_r,False)
        c,nc=run(code,cert_c,True)
        results=[]
        for i,x in enumerate(r):
            for j,y in enumerate(c):
                mm=V.mismatch(x,y)
                result,reason=("unsat",None) if mm is None else decide(shared.axioms()+list(x.path)+list(y.path)+[mm])
                results.append(result)
                emit(stage="composed_path_pair",reference=i,candidate=j,result=result,reason=reason)
    ok=bool(results) and all(x=="unsat" for x in results)
    emit(stage="composition_final",domains_proved=nr+nc,path_pairs=len(results),outcomes=dict(Counter(results)),independent_equivalence="proved" if ok else "not_proved",official_equivalence=False,scope="observational equivalence only; no gas or acceptance claim")
    if not ok:raise SystemExit("Composition not proved")

def main(output,frontier):
    sys.path.insert(0,"/trusted")
    from ratchet import evm_miter as V
    cfg=V.load_target(TARGET)
    f=json.loads(frontier.read_text())
    assert f["scope"]=="latest-final" and V.reference_hash(cfg)==DESCRIPTOR==f["ledger_record"]["reference_hash"]
    assert hashlib.sha256(cfg["reference"]).hexdigest()==RAW_HASH
    compiler={"language":"Yul","optimize":False,"optimize_runs":200,"via_ir":False}
    src=make_source("direct","sparse")
    code=V.compile_source(src,compiler)
    assert len(code)==869 and hashlib.sha256(code).hexdigest()==EXPECTED
    assert V.compile_source(src,compiler)==code
    (output/"candidate.json").write_text(json.dumps({"format":"evm-equivalence-v1","target":TARGET,"source":src,"compiler":compiler,"bytecode":"0x"+code.hex()},indent=2)+"\n")
    expected=expected_poly()
    c=certify(code,True,expected)
    r=certify(cfg["reference"],False,expected)
    compose(code,cfg["reference"],cfg,c,r)

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
