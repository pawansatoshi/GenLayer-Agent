"""Cross-round lazy WHIR polynomial interpolation.
All field reductions between folding rounds removed, using integer bounds
and a positive field-zero offset at the packed-lane boundary.
Public arithmetic experiment; unchanged stock checker.
"""
import hashlib,json,random,sys
from pathlib import Path
try:
    from .whir_johnson_screen import P,frontier,screen,emit
    from .whir_johnson_bilinear import R
    from .whir_johnson_kronecker_swar import generate
except ImportError:
    from whir_johnson_screen import P,frontier,screen,emit
    from whir_johnson_bilinear import R
    from whir_johnson_kronecker_swar import generate
B=1<<128
W=1<<256
H=(P-1)//2
NORM=[sum(abs(R[i+j][k]) for i in range(5) for j in range(5)) for k in range(5)]
assert max(NORM)==10
def bounds(center):
    h=H if center else P-1
    a1=P-1+10*h*(P-1)
    a2=a1*(1+20*h)
    bias=(a2//P+1)*P
    a3=bias+a2+20*h*a2
    final=(a3//P+1)*P
    assert a2+bias<B and a3+final<W
    assert bias%P==final%P==0
    return h,a1,a2,bias,a3,final
def coeff(a,k,j):return sum(a[i]*R[i+j][k] for i in range(5))
def fold(l,r,a):
    return [l[k]+sum((r[j]-l[j])*coeff(a,k,j) for j in range(5)) for k in range(5)]
def lazy(x,aa,center):
    h,a1,a2,bias,a3,final=bounds(center)
    if center:aa=[[(a+H)%P-H for a in v] for v in aa]
    t=[[x[i][k]+B*x[i+4][k] for k in range(5)] for i in range(4)]
    u=fold(fold(t[0],t[1],aa[0]),fold(t[2],t[3],aa[0]),aa[1])
    v=[(a+bias*(1+B))%W for a in u]
    f=fold([a%B for a in v],[a//B for a in v],aa[2])
    assert all(abs(x)<=a3 for x in f)
    return [(a+final)%P for a in f]
def reference(x,aa):
    for a in aa:
        x=[[v%P for v in fold(x[j],x[j+1],a)] for j in range(0,len(x),2)]
    return x[0]
def selfcheck():
    rng=random.Random(698)
    def elem():return [rng.randrange(P) for _ in range(5)]
    for center in (True,False):
        for i in range(8192):
            x=[elem() for _ in range(8)];aa=[elem() for _ in range(3)]
            assert lazy(x,aa,center)==reference(x,aa)
        for x0 in (0,P-1,H,H+1):
            for a0 in (0,P-1,H,H+1):
                x=[[x0 if (i+j)%2 else P-1-x0 for j in range(5)] for i in range(8)]
                aa=[[a0 if (i+j)%2 else P-1-a0 for j in range(5)] for i in range(3)]
                assert lazy(x,aa,center)==reference(x,aa)
        h,a1,a2,bias,a3,final=bounds(center)
        emit(stage="cross_round_math",centered=center,full_round_checks=8208,intermediate_field_mods=0,first_bound=a1,second_bound=a2,split_bias=bias,final_bound=a3,final_bias=final)
def add(xs):
    if not xs:return "0"
    v=xs[0]
    for x in xs[1:]:v=f"add({v},{x})"
    return v
def coefficient(k,j):
    pos=[];neg=[]
    for i in range(5):
        w=R[i+j][k]
        if w:
            s=f"mload({2048+32*i})"
            if abs(w)>1:s=f"mul({s},{abs(w)})"
            (pos if w>0 else neg).append(s)
    return f"sub({add(pos)},{add(neg)})" if neg else add(pos)
def source(center,unroll):
    h,a1,a2,bias,a3,final=bounds(center)
    s=generate(True,False)
    start=s.index('  mstore(0,calldataload(4))')
    prefix=s[:start]
    bad=s[s.index('  function bad('):s.index('  function spreadWord(')]
    lines=[prefix,'  mstore(0,calldataload(4)) mstore(32,calldataload(36))',
           '  let state := keccak256(0,64)']
    for i in range(4):
        for k in range(5):
            lines.append(f'  mstore({512+160*i+32*k},or(and(shr({32*k},mload({128+32*i})),0xffffffff),shl(128,and(shr({32*k},mload({256+32*i})),0xffffffff))))')
    for r in range(3):
        lines.append(f'  mstore(0,state) mstore(32,{r}) state := keccak256(0,64)')
        for i in range(5):
            a=f'mod(and(shr({48*i},state),0xffffffffffff),{P})'
            if center:a=f'sub(mod(add({a},{H}),{P}),{H})'
            lines.append(f'  mstore({2048+32*i},{a})')
        if r==0:lines+=['  matrix(512,672,1152)','  matrix(832,992,1312)']
        elif r==1:
            lines+=['  matrix(1152,1312,1472)']
            for k in range(5):
                lines+=['  {',f'    let v := add(mload({1472+32*k}),{bias*(1+B)})',
                        f'    mstore({1632+32*k},and(v,{B-1})) mstore({1792+32*k},shr(128,v))','  }']
        else:lines+=['  matrix(1632,1792,1472)']
    lines+=['  let folded := 0']
    for k in range(5):
        lines.append(f'  folded := or(folded,shl({32*k},mod(add(mload({1472+32*k}),{final}),{P})))')
    lines+=['  mstore(0,state) mstore(32,folded) mstore(0,keccak256(0,64)) mstore(64,ok) return(0,96)',bad,
            '  function matrix(leftPtr,rightPtr,outPtr) {']
    if unroll:
        for j in range(5):
            lines.append(f'    let d{j} := sub(mload(add(rightPtr,{32*j})),mload(add(leftPtr,{32*j})))')
        for k in range(5):
            terms=[f'mul(d{j},{coefficient(k,j)})' for j in range(5)]
            lines.append(f'    mstore(add(outPtr,{32*k}),{add([f"mload(add(leftPtr,{32*k}))"]+terms)})')
    else:
        for k in range(5):
            terms=[f'mul(sub(mload(add(rightPtr,{32*j})),mload(add(leftPtr,{32*j}))),{coefficient(k,j)})' for j in range(5)]
            lines.append(f'    mstore(add(outPtr,{32*k}),{add([f"mload(add(leftPtr,{32*k}))"]+terms)})')
    return "\n".join(lines+['  }','} }'])+"\n"
def prepare(path):
    selfcheck()
    f=frontier();emit(stage="frontier",**f)
    variants=[]
    for center in (True,False):
        for unroll in (True,False):
            src=source(center,unroll)
            for opt in (True,False):
                variants.append(dict(name=f"lazy_c{int(center)}_r{int(unroll)}_{'opt' if opt else 'raw'}",source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),compiler=dict(language="Yul",optimize=opt,optimize_runs=200,via_ir=False)))
    path.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="screen":screen(*map(Path,sys.argv[2:]))
    elif sys.argv[1]=="self-test":selfcheck()
    else:raise SystemExit("unknown mode")
