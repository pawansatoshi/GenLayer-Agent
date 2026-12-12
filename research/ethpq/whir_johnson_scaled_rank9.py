"""Eight finite evaluation points plus infinity; deferred rational scale.

An exact rank-nine integer circuit for the public quintic multiplication,
with shared addition chains for evaluation and final-only scale correction.
Bounded research benchmark, not a claim of official acceptance.
"""
import hashlib,json,math,random,sys
from pathlib import Path
from collections import Counter
try:
    from .whir_johnson_screen import P,frontier,screen,emit
    from .whir_johnson_bilinear import R
    from .whir_johnson_compact import generator,BASE,add
except ImportError:
    from whir_johnson_screen import P,frontier,screen,emit
    from whir_johnson_bilinear import R
    from whir_johnson_compact import generator,BASE,add
W=1<<256
B=1<<128
H=(P-1)//2
NODES=tuple(range(-3,5))
D=5040
def poly_at_roots(nodes):
    p=[1]
    for x in nodes:
        q=[0]*(len(p)+1)
        for j,v in enumerate(p):q[j]-=x*v;q[j+1]+=v
        p=q
    return p
def reduce_poly(p):
    return [sum(x*R[j][k] for j,x in enumerate(p)) for k in range(5)]
def rows_for(nodes):
    den=[math.prod(x-y for y in nodes if x!=y) for x in nodes]
    scale=math.lcm(*map(abs,den))
    cols=[reduce_poly([v*(scale//d) for v in poly_at_roots([y for y in nodes if y!=x])]) for x,d in zip(nodes,den)]
    cols.append(reduce_poly([scale*v for v in poly_at_roots(nodes)]))
    return scale,[list(row) for row in zip(*cols)]
def evaluate(a,nodes):
    return [sum(v*x**i for i,v in enumerate(a)) for x in nodes]+[a[-1]]
def mul_scaled(a,b,nodes,rows):
    v=[x*y for x,y in zip(evaluate(a,nodes),evaluate(b,nodes))]
    return [sum(x*y for x,y in zip(r,v)) for r in rows]
def ref_mul(a,b):
    return [sum(a[i]*b[j]*R[i+j][k] for i in range(5) for j in range(5)) for k in range(5)]
def fold(l,r,a,nodes,rows,scale):
    return [scale*x+y for x,y in zip(l,mul_scaled(a,[y-x for x,y in zip(l,r)],nodes,rows))]
def bounds(scale):
    a1=scale*(P-1+10*H*(P-1))
    a2=scale*a1*(1+20*H)
    bias=(a2//P+1)*P
    a3=scale*(bias+a2+20*H*a2)
    final=(a3//P+1)*P
    assert a2+bias<B and a3+final<W
    return a1,a2,bias,a3,final
def lazy(x,a,nodes,rows,scale):
    _,_,bias,a3,final=bounds(scale)
    a=[[(v+H)%P-H for v in t] for t in a]
    t=[[x[i][k]+B*x[i+4][k] for k in range(5)] for i in range(4)]
    u=fold(fold(t[0],t[1],a[0],nodes,rows,scale),fold(t[2],t[3],a[0],nodes,rows,scale),a[1],nodes,rows,scale)
    v=[(z+bias*(1+B))%W for z in u]
    z=fold([z%B for z in v],[z//B for z in v],a[2],nodes,rows,scale)
    assert all(abs(t)<=a3 for t in z)
    inv=pow(scale**3,-1,P)
    return [((t+final)*inv)%P for t in z]
def reference(x,a):
    for c in a:
        x=[[(v+w)%P for v,w in zip(x[i],ref_mul(c,[b-z for z,b in zip(x[i],x[i+1])]))] for i in range(0,len(x),2)]
    return x[0]
def chain_eval(a,nodes):
    # Share even and odd powers between positive/negative points.
    out={0:a[0]}
    for x in sorted(set(abs(n) for n in nodes)-{0}):
        e=a[0]+x*x*(a[2]+x*x*a[4])
        o=x*(a[1]+x*x*a[3])
        out[x]=e+o;out[-x]=e-o
    return [out[x] for x in nodes]+[a[-1]]
def selfcheck():
    rng=random.Random(698)
    def elem():return [rng.randrange(P) for _ in range(5)]
    families=[]
    for nodes in (tuple(range(-3,5)),tuple(range(-4,4))):
        scale,rows=rows_for(nodes)
        assert scale==D
        for i in range(5):
            for j in range(5):
                a=[int(k==i) for k in range(5)];b=[int(k==j) for k in range(5)]
                assert mul_scaled(a,b,nodes,rows)==[scale*x for x in ref_mul(a,b)]
        for _ in range(4096):
            a=[rng.randrange(-W,W) for _ in range(5)];b=[rng.randrange(-W,W) for _ in range(5)]
            assert chain_eval(a,nodes)==evaluate(a,nodes)
            assert mul_scaled(a,b,nodes,rows)==[scale*x for x in ref_mul(a,b)]
        for _ in range(2048):
            x=[elem() for _ in range(8)];a=[elem() for _ in range(3)]
            assert lazy(x,a,nodes,rows,scale)==reference(x,a)
        a1,a2,bias,a3,final=bounds(scale)
        emit(stage="scaled_rank9_math",nodes=nodes,denominator=scale,basis_checks=125,wide_integer_checks=4096,full_round_checks=2048,variable_products=9,second_bound_bits=a2.bit_length(),intermediate_field_mods=0,split_bias=bias,final_bias=final)
        families.append((nodes,scale,rows))
    return families
def lin(items,weights):
    pos=[];neg=[]
    for x,w in zip(items,weights):
        if w:
            s=x if abs(w)==1 else f"mul({x},{abs(w)})"
            (pos if w>0 else neg).append(s)
    return f"sub({add(pos)},{add(neg)})" if neg else add(pos)
def candidate(nodes,scale,rows,chain):
    _,_,bias,_,final=bounds(scale)
    # Reuse compact public ABI and checksum. Replace only arithmetic helpers.
    base=generator(True,"register",True)
    start=base.index("  function loadCoeffs(")
    prefix=base[:start]
    # Replace both old offsets by newly proved scale-aware offsets.
    # Old constants are recomputed by the same imported generator.
    try:from .whir_johnson_cross_round import bounds as old_bounds
    except ImportError:from whir_johnson_cross_round import bounds as old_bounds
    _,_,_,old_bias,_,old_final=old_bounds(True)
    prefix=prefix.replace(str(old_bias*(1+B)),str(bias*(1+B))).replace(str(old_final),str(final))
    old=f"mod(add(mload(add(512,k)),{final}),{P})"
    assert old in prefix
    prefix=prefix.replace(old,f"mulmod(add(mload(add(512,k)),{final}),{pow(scale**3,-1,P)},{P})")
    lines=[prefix,"  function loadCoeffs(challengeWord) {"]
    for i in range(5):
        lines.append(f"    mstore({BASE+32*i},sub(mod(add(and(shr({48*i},challengeWord),0xffffffffffff),{H}),{P}),{H}))")
    # Amortize challenge evaluations over both first-round matrices.
    lines.append("    evaluateWords(1152,1440)")
    lines+=["  }","  function evaluateWords(src,dst) {"]
    if chain:
        lines += ["    let a0 := mload(src)","    let a1 := mload(add(src,32))","    let a2 := mload(add(src,64))","    let a3 := mload(add(src,96))","    let a4 := mload(add(src,128))"]
        for x in sorted(set(abs(n) for n in nodes)-{0}):
            lines += ["    {",f"      let even := add(a0,mul({x*x},add(a2,mul({x*x},a4))))",f"      let odd := mul({x},add(a1,mul({x*x},a3)))"]
            for n in (x,-x):
                if n in nodes:lines.append(f"      mstore(add(dst,{32*nodes.index(n)}),{'add' if n>0 else 'sub'}(even,odd))")
            lines += ["    }"]
        lines += [f"    mstore(add(dst,{32*nodes.index(0)}),a0)","    mstore(add(dst,256),a4)"]
    else:
        for i,n in enumerate(nodes):
            e=lin([f"mload(add(src,{32*j}))" for j in range(5)],[n**j for j in range(5)])
            lines.append(f"    mstore(add(dst,{32*i}),{e})")
        lines.append("    mstore(add(dst,256),mload(add(src,128)))")
    lines+=["  }","  function matrix(leftPtr,rightPtr) {"]
    for j in range(5):lines.append(f"    mstore({1728+32*j},sub(mload(add(rightPtr,{32*j})),mload(add(leftPtr,{32*j}))))")
    lines.append("    evaluateWords(1728,1888)")
    for i in range(9):lines.append(f"    mstore({1888+32*i},mul(mload({1440+32*i}),mload({1888+32*i})))")
    for k,row in enumerate(rows):
        e=lin([f"mload({1888+32*i})" for i in range(9)],row)
        lines.append(f"    mstore(add(leftPtr,{32*k}),add(mul({scale},mload(add(leftPtr,{32*k}))),{e}))")
    return "\n".join(lines+["  }","} }"])+"\n"
def prepare(path):
    families=selfcheck()
    f=frontier();emit(stage="frontier",**f)
    variants=[]
    for i,(nodes,scale,rows) in enumerate(families):
        for chain in (False,True):
            src=candidate(nodes,scale,rows,chain)
            for opt in (False,True):
                variants.append(dict(name=f"scaled_rank9_{i}_chain{int(chain)}_{'opt' if opt else 'raw'}",source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),compiler=dict(language="Yul",optimize=opt,optimize_runs=200,via_ir=False)))
    path.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="screen":screen(*map(Path,sys.argv[2:]))
    elif sys.argv[1]=="self-test":selfcheck()
    else:raise SystemExit("unknown mode")
