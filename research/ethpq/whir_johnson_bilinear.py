"""WHIR Johnson independent bilinear/fused interpolation experiment.

Derive exact coefficient matrices, prove by checking every bilinear basis
pair, then compare actual generated Yul via the unchanged stock checker.
No external claim or wallet use. Signed arithmetic is modulo 2^256 until
an explicitly bounded positive field-zero bias precedes reduction.
"""
import hashlib,json,math,random,sys
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
try:
    from .whir_johnson_screen import P,frontier,source,screen,emit
except ImportError:
    from whir_johnson_screen import P,frontier,source,screen,emit

def reduction(t):
    t=list(t)
    for k in range(8,4,-1):
        t[k-5]+=t[k];t[k-3]-=t[k]
    return t[:5]

R=[reduction([int(i==k) for i in range(9)]) for k in range(9)]
pairs=[(i,j) for i in range(5) for j in range(i+1,5)]
nodes=list(range(-4,5))

@lru_cache(maxsize=1)
def rank15():
    # v_i=a_i*b_i; v_ij=(a_i+a_j)*(b_i+b_j).
    # Cross terms are v_ij-v_i-v_j. Fuse reduction into each row.
    cols=[]
    for i in range(5):
        cols.append([R[2*i][k]-sum(R[i+j][k] for j in range(5) if j!=i) for k in range(5)])
    cols.extend(R[i+j] for i,j in pairs)
    rows=[tuple(col[k] for col in cols) for k in range(5)]
    return rows

def poly_mul(a,b):
    t=[Fraction(0)]*(len(a)+len(b)-1)
    for i,x in enumerate(a):
        for j,y in enumerate(b):t[i+j]+=x*y
    return t

@lru_cache(maxsize=1)
def rank9():
    # Lagrange basis, interpolated over Q then reduced modulo X^5+X^2-1.
    # Every denominator is coprime to p; use one modular inverse per output.
    cols=[]
    for x in nodes:
        pol=[Fraction(1)];den=1
        for y in nodes:
            if y!=x:
                pol=poly_mul(pol,[-y,1]);den*=x-y
        cols.append(reduction([c/den for c in pol]))
    rows=[]
    for k in range(5):
        row=[col[k] for col in cols]
        d=math.lcm(*(v.denominator for v in row))
        assert math.gcd(d,P)==1
        rows.append((d,tuple(int(v*d) for v in row)))
    return rows

def evaluations(a,b,mode):
    if mode=="pair15":
        return [a[i]*b[i] for i in range(5)]+[(a[i]+a[j])*(b[i]+b[j]) for i,j in pairs]
    return [sum(a[i]*x**i for i in range(5))*sum(b[i]*x**i for i in range(5)) for x in nodes]

def calculate(a,b,mode):
    v=evaluations(a,b,mode)
    rows=[(1,r) for r in rank15()] if mode=="pair15" else rank9()
    results=[]
    for d,row in rows:
        n=sum(x*y for x,y in zip(row,v))
        assert n%d==0
        results.append((n//d)%P)
    return results

def reference(a,b):
    t=[0]*9
    for i,x in enumerate(a):
        for j,y in enumerate(b):t[i+j]+=x*y
    return [x%P for x in reduction(t)]

def bounds(mode):
    if mode=="pair15":
        limits=[(P-1)**2]*5+[4*(P-1)**2]*10
        rows=[(1,r) for r in rank15()]
    else:
        limits=[((P-1)*sum(abs(x)**i for i in range(5)))**2 for x in nodes]
        rows=rank9()
    result=[]
    for d,row in rows:
        bound=sum(abs(w)*b for w,b in zip(row,limits))
        bias=(bound//P+1)*P
        assert 0<=bound<bias and bias%P==0 and bias+bound<1<<256
        result.append((d,row,bias,bound))
    return result

def selfcheck():
    rng=random.Random(698)
    vectors=[[0]*5,[P-1]*5]+[[int(j==i) for j in range(5)] for i in range(5)]
    cases=[(a,b) for a in vectors for b in vectors]
    cases += [([rng.randrange(P) for _ in range(5)],[rng.randrange(P) for _ in range(5)]) for _ in range(8192)]
    for mode in ("pair15","toom9"):
        # Basis checks establish equality of all 25 bilinear coefficients,
        # over integers (not merely random residues).
        rows=[(1,r) for r in rank15()] if mode=="pair15" else rank9()
        for i in range(5):
            for j in range(5):
                a=[int(k==i) for k in range(5)];b=[int(k==j) for k in range(5)]
                v=evaluations(a,b,mode)
                for k,(d,row) in enumerate(rows):
                    assert sum(x*y for x,y in zip(row,v))==d*R[i+j][k]
        for a,b in cases:assert calculate(a,b,mode)==reference(a,b)
        b=bounds(mode)
        emit(stage="bilinear_math",variant=mode,basis_checks=125,concrete_checks=len(cases),
             variable_products=15 if mode=="pair15" else 9,weights=sum(sum(w!=0 for w in row) for _,row,_,_ in b),
             denominators=[d for d,_,_,_ in b],max_numerator_bits=max((bias+bound).bit_length() for _,_,bias,bound in b))
    # Negative control: omitted cross term violates x0*x1 basis.
    assert R[1][1]==1 and rank15()[1][5]==1
    emit(stage="negative_control",result="nonzero_cross_term_required")

def plus(a,b):return f"add({a},{b})"
def weighted(items,weights):
    pos=[];neg=[]
    for item,w in zip(items,weights):
        if w:
            x=item if abs(w)==1 else f"mul({item},{abs(w)})"
            (pos if w>0 else neg).append(x)
    def total(xs):
        if not xs:return "0"
        out=xs[0]
        for x in xs[1:]:out=plus(out,x)
        return out
    return total(pos),total(neg)
def product_source(mode):
    src=source("scalar")
    prefix,sep,_=src.partition("  function product(a,b) -> out {")
    assert sep
    lines=[prefix+sep]
    items=[]
    if mode=="pair15":
        expr=[f"mul(lane(a,{i}),lane(b,{i}))" for i in range(5)]
        expr.extend(f"mul(add(lane(a,{i}),lane(a,{j})),add(lane(b,{i}),lane(b,{j})))" for i,j in pairs)
    else:
        expr=[]
        for x in nodes:
            def evalpoly(v):
                pos,neg=weighted([f"lane({v},{i})" for i in range(5)],[x**i for i in range(5)])
                return f"sub({pos},{neg})"
            expr.append(f"mul({evalpoly('a')},{evalpoly('b')})")
    # Scratch is disjoint from the 128..383-byte evaluation array.
    for i,e in enumerate(expr):
        slot=512+32*i;lines.append(f"    mstore({slot},{e})");items.append(f"mload({slot})")
    for k,(d,row,bias,bound) in enumerate(bounds(mode)):
        pos,neg=weighted(items,row)
        num=f"mod(sub(add({bias},{pos}),{neg}),{P})"
        if d!=1:num=f"mulmod({num},{pow(d,-1,P)},{P})"
        lines.append(f"    out := or(out,shl({32*k},{num}))")
    return "\n".join(lines+["  }","} }"])+"\n"

def prepare(path):
    selfcheck()
    f=frontier();emit(stage="frontier",**f)
    variants=[]
    for mode in ("pair15","toom9"):
        src=product_source(mode)
        for opt in (False,True):
            variants.append(dict(name=mode+("_opt" if opt else "_raw"),source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),
                compiler=dict(language="Yul",optimize=opt,optimize_runs=200,via_ir=False)))
    path.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="self-test":selfcheck()
    elif sys.argv[1]=="screen":screen(*map(Path,sys.argv[2:]))
    else:raise SystemExit("unknown mode")
