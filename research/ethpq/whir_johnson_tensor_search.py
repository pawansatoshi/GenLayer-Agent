"""Bounded signed bilinear tensor circuit synthesis for public WHIR.
Search elementary unimodular input bases and pair signs, prove all tensor
coefficients exactly over integers, then benchmark selected full EVM code.
Cost model counts arithmetic only; never claim a universal gas lower bound.
"""
import hashlib,json,random,sys,itertools
from pathlib import Path
try:
    from .whir_johnson_screen import P,frontier,screen,emit
    from .whir_johnson_bilinear import R
    from .whir_johnson_compact import generator,BASE,add
except ImportError:
    from whir_johnson_screen import P,frontier,screen,emit
    from whir_johnson_bilinear import R
    from whir_johnson_compact import generator,BASE,add
PAIRS=list(itertools.combinations(range(5),2))
W=1<<256
def identity():return [[int(i==j) for j in range(5)] for i in range(5)]
def basis(change):
    T=identity();U=identity()
    if change:
        i,j,v=change;T[i][j]=v;U[i][j]=-v
    assert all(sum(T[i][k]*U[k][j] for k in range(5))==int(i==j) for i in range(5) for j in range(5))
    C=[[[sum(U[a][i]*U[b][j]*R[a+b][k] for a in range(5) for b in range(5)) for j in range(5)] for i in range(5)] for k in range(5)]
    return T,C
def circuit(C,signs):
    rows=[]
    for k,c in enumerate(C):
        d=[c[i][i] for i in range(5)]
        for (i,j),s in zip(PAIRS,signs):
            d[i]-=s*c[i][j];d[j]-=s*c[i][j]
        rows.append(d+[s*c[i][j] for (i,j),s in zip(PAIRS,signs)])
    return rows
def cost(rows,change):
    active=[any(r[i] for r in rows) for i in range(15)]
    rank=sum(active)
    form_adds=2*sum(active[5:])+(2 if change else 0)
    form_mul=2 if change and abs(change[2])>1 else 0
    combine=sum(max(0,sum(v!=0 for v in r)-1) for r in rows)
    # Account for negative-only forms with a leading zero subtraction.
    combine+=sum(not any(v>0 for v in r) and any(v<0 for v in r) for r in rows)
    const_mul=sum(abs(v)>1 for r in rows for v in r)
    # Five additions to incorporate the left element are common to all.
    estimate=5*(rank+form_mul+const_mul)+3*(form_adds+combine+5)
    return estimate,rank,form_adds,combine,const_mul
def eval_circuit(a,d,change,signs,rows):
    if change:
        i,j,v=change;a=a[:];d=d[:];a[i]+=v*a[j];d[i]+=v*d[j]
    prod=[a[i]*d[i] for i in range(5)]+[(a[i]+s*a[j])*(d[i]+s*d[j]) for (i,j),s in zip(PAIRS,signs)]
    return [sum(x*y for x,y in zip(r,prod)) for r in rows]
def ref(a,d):return [sum(a[i]*d[j]*R[i+j][k] for i in range(5) for j in range(5)) for k in range(5)]
def search():
    changes=[None]+[(i,j,v) for i in range(5) for j in range(5) if i!=j for v in (-2,-1,1,2)]
    masks=[tuple(-1 if (m>>i)&1 else 1 for i in range(10)) for m in range(1024)]
    best={};hist={};count=0
    for change in changes:
        _,C=basis(change)
        for signs in masks:
            rows=circuit(C,signs);metric=cost(rows,change)
            count+=1;hist[metric[1]]=hist.get(metric[1],0)+1
            label="identity" if change is None else "basis"
            key=(metric,repr(change),signs)
            if label not in best or key<best[label][0]:best[label]=(key,change,signs,rows)
    assert count==82944
    rng=random.Random(698)
    for label,(_,change,signs,rows) in best.items():
        for i in range(5):
            for j in range(5):
                a=[int(k==i) for k in range(5)];d=[int(k==j) for k in range(5)]
                assert eval_circuit(a,d,change,signs,rows)==ref(a,d)
        for _ in range(4096):
            a=[rng.randrange(-W,W) for _ in range(5)];d=[rng.randrange(-W,W) for _ in range(5)]
            assert eval_circuit(a,d,change,signs,rows)==ref(a,d)
        emit(stage="tensor_circuit",family=label,basis_change=change,signs=signs,rows=rows,cost_model=cost(rows,change),exact_basis_checks=125,wide_integer_checks=4096)
    # Conservative scoped floor: nine variable multiplications in field
    # rank model cost >=45 gas if implemented with ordinary EVM MUL.
    # Does not bound packed/alternative implementations or total gas.
    emit(stage="search_summary",circuits=count,unimodular_bases=len(changes),rank_histogram=hist,field_rank_lower_bound=9,ordinary_mul_only_floor=45,universal_gas_bound=False)
    return best
def linear(items,weights):
    pos=[];neg=[]
    for x,w in zip(items,weights):
        if w:
            s=x if abs(w)==1 else f"mul({x},{abs(w)})"
            (pos if w>0 else neg).append(s)
    return f"sub({add(pos)},{add(neg)})" if neg else add(pos)
def candidate(change,signs,rows,mode):
    base=generator(False,"register",True)
    prefix=base[:base.index("  function matrix(")]
    lines=[prefix,"  function matrix(leftPtr,rightPtr) {"]
    # Disjoint scratch after coefficient dictionary, reused across folds.
    D=1440;A=1600;V=1760
    for i in range(5):
        lines.append(f"    mstore({D+32*i},sub(mload(add(rightPtr,{32*i})),mload(add(leftPtr,{32*i}))))")
        lines.append(f"    mstore({A+32*i},mload({BASE+32*i}))")
    if change:
        i,j,v=change
        for b in (D,A):
            lines.append(f"    mstore({b+32*i},{linear([f'mload({b+32*i})',f'mload({b+32*j})'],[1,v])})")
    def value(b,i):return f"mload({b+32*i})"
    active=[any(r[i] for r in rows) for i in range(15)]
    for i in range(5):
        if active[i]:lines.append(f"    mstore({V+32*i},mul({value(A,i)},{value(D,i)}))")
    for k,((i,j),s) in enumerate(zip(PAIRS,signs),5):
        if active[k]:
            a=linear([value(A,i),value(A,j)],[1,s]);d=linear([value(D,i),value(D,j)],[1,s])
            lines.append(f"    mstore({V+32*k},mul({a},{d}))")
    for k,row in enumerate(rows):
        items=[value(V,i) for i in range(15)]
        if mode=="fused":
            items=[f"mload(add(leftPtr,{32*k}))"]+items
            expr=linear(items,[1]+row)
        else:expr=f"add(mload(add(leftPtr,{32*k})),{linear(items,row)})"
        lines.append(f"    mstore(add(leftPtr,{32*k}),{expr})")
    return "\n".join(lines+["  }","} }"])+"\n"
def prepare(path):
    best=search()
    f=frontier();emit(stage="frontier",**f)
    variants=[]
    for label,(_,change,signs,rows) in best.items():
        for mode in ("fused","separate"):
            src=candidate(change,signs,rows,mode)
            for opt in (False,True):
                variants.append(dict(name=f"tensor_{label}_{mode}_{'opt' if opt else 'raw'}",source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),compiler=dict(language="Yul",optimize=opt,optimize_runs=200,via_ir=False)))
    path.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="screen":screen(*map(Path,sys.argv[2:]))
    else:raise SystemExit("unknown mode")
