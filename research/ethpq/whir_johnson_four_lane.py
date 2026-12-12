"""Four-lane centered WHIR arithmetic with reversible output basis.

Four signed 64-bit lanes in one EVM word. Change output basis y2=x2+x0
so the worst bilinear coefficient norm is 8, not 10. Recover x2 after
canonical reduction. Pure public defensive equivalence research.
"""
import hashlib,json,random,sys
from pathlib import Path
try:
    from .whir_johnson_screen import P,frontier,source,screen,emit
    from .whir_johnson_bilinear import R,reference
except ImportError:
    from whir_johnson_screen import P,frontier,source,screen,emit
    from whir_johnson_bilinear import R,reference
H=(P-1)//2
B=1<<64
W=1<<256
M=W-1
Q=[list(r) for r in R]
for r in Q:r[2]+=r[0]
NORM=[sum(abs(Q[i+j][k]) for i in range(5) for j in range(5)) for k in range(5)]
# L is canonical and transformed row 2 contains two L coordinates.
BOUND=max(NORM)*H*H+2*(P-1)
BIAS=(BOUND//P+1)*P
assert NORM==[6,5,6,8,7]
assert BIAS>BOUND and BIAS+BOUND<B and BIAS%P==0
def centered(x):return (x+H)%P-H
def pack(a):return sum(x<<(64*i) for i,x in enumerate(a))
def batch(left,right,alpha):
    n=len(left);assert n in (1,2,4)
    a=[centered(x) for x in alpha]
    diff=[pack([centered(right[i][j]-left[i][j]) for i in range(n)]) for j in range(5)]
    l=[pack([left[i][j]+(left[i][0] if j==2 else 0) for i in range(n)]) for j in range(5)]
    bias=pack([BIAS]*n)
    y=[]
    for k in range(5):
        coeff=[sum(Q[i+j][k]*a[i] for i in range(5)) for j in range(5)]
        v=(bias+l[k]+sum(x*z for x,z in zip(coeff,diff)))&M
        y.append([((v>>(64*i))&(B-1))%P for i in range(n)])
    return [[(y[k][i]-y[0][i])%P if k==2 else y[k][i] for k in range(5)] for i in range(n)]
def selfcheck():
    # Bilinear basis equivalence and inverse transformation.
    for i in range(5):
        for j in range(5):
            y=Q[i+j][:]
            y[2]-=y[0]
            assert y==R[i+j]
    assert sum(abs(R[i+j][2]) for i in range(5) for j in range(5))==10
    assert 10*H*H>1<<63 # negative control: naive signed four-lane bound fails
    rng=random.Random(698)
    def element():return [rng.randrange(P) for _ in range(5)]
    def expect(l,r,a):return [(x+y)%P for x,y in zip(l,reference(a,[(x-y)%P for x,y in zip(r,l)]))]
    count=0
    for n in (1,2,4):
        vectors=[[0]*5,[P-1]*5,[H]*5,[H+1]*5]
        for l in vectors:
            for r in vectors:
                for a in vectors:
                    assert batch([l]*n,[r]*n,a)==[expect(l,r,a)]*n;count+=n
        for _ in range(4096):
            l=[element() for _ in range(n)];r=[element() for _ in range(n)];a=element()
            assert batch(l,r,a)==[expect(x,y,a) for x,y in zip(l,r)];count+=n
    for _ in range(1024):
        layer=[element() for _ in range(8)];ref=layer[:]
        for n in (4,2,1):
            a=element()
            layer=batch(layer[::2],layer[1::2],a)
            ref=[expect(x,y,a) for x,y in zip(ref[::2],ref[1::2])]
            assert layer==ref
    emit(stage="four_lane_math",basis_checks=125,individual_fold_checks=count,full_three_round_checks=1024,original_row2_norm=10,transformed_norm=NORM,bound=BOUND,bias=BIAS,radix=B,negative_controls=1)
def add(xs):
    if not xs:return "0"
    v=xs[0]
    for x in xs[1:]:v=f"add({v},{x})"
    return v
def signed(items,weights):
    pos=[];neg=[]
    for x,w in zip(items,weights):
        if w:
            v=x if abs(w)==1 else f"mul({x},{abs(w)})"
            (pos if w>0 else neg).append(v)
    return f"sub({add(pos)},{add(neg)})" if neg else add(pos)
def generator(unroll):
    # Reuse exact reference ABI/transcript envelope, but change the entire
    # fold layer to joint packed lanes with centered challenges/differences.
    src=source("scalar")
    start=src.index("  let width := 8")
    end=src.index("  let folded :=")
    a=src[:start];tail=src[end:src.index("  function minus(")]
    lines=[a,"  let width := 8",
        "  for { let r := 0 } lt(r,3) { r := add(r,1) } {",
        "    mstore(0,state) mstore(32,r) state := keccak256(0,64)",
        "    width := shr(1,width)",
        "    batch(width,state)",
        "  }",tail,
        f"  function center(x) -> y {{ y := sub(mod(add(x,{H}),{P}),{H}) }}",
        "  function batch(n,challengeWord) {"]
    # Store signed centered challenge coefficients separately, all scratch
    # addresses >=512, disjoint from hash/return and 128..383-byte input.
    for i in range(5):
        lines.append(f"    mstore({512+32*i},center(and(shr({48*i},challengeWord),0xffffffffffff)))")
    for j in range(5):
        lines.append(f"    mstore({672+32*j},0) mstore({832+32*j},0)")
    lines.append("    let bias := 0")
    lines.append("    for { let i := 0 } lt(i,n) { i := add(i,1) } {")
    lines+=["      let sh := shl(6,i)","      let l := mload(add(128,sh))","      let rr := mload(add(160,sh))",f"      bias := add(bias,shl(sh,{BIAS}))"]
    for j in range(5):
        v=f"lane(l,{j})"
        if j==2:v=f"add({v},lane(l,0))"
        d=f"center(sub(add(lane(rr,{j}),{P}),lane(l,{j})))"
        lines.append(f"      mstore({672+32*j},add(mload({672+32*j}),shl(sh,{d})))")
        lines.append(f"      mstore({832+32*j},add(mload({832+32*j}),shl(sh,{v})))")
    lines.append("    }")
    # One matrix multiply on the packed independent lanes. Signed two's
    # complement arithmetic is exact modulo 2^256; final positive field-zero
    # bias places each lane in [0,2^64), so extraction is exact.
    for k in range(5):
        terms=[]
        for j in range(5):
            weights=[Q[i+j][k] for i in range(5)]
            coef=signed([f"mload({512+32*i})" for i in range(5)],weights)
            terms.append(f"mul(mload({672+32*j}),{coef})")
        lines.append(f"    mstore({992+32*k},{add(['bias',f'mload({832+32*k})']+terms)})")
    lines.append("    for { let i := 0 } lt(i,n) { i := add(i,1) } {")
    lines.append("      let sh := shl(6,i)")
    if unroll:
        lines.append(f"      let y0 := mod(and(shr(sh,mload(992)),{B-1}),{P})")
        lines.append("      let out := y0")
        for k in range(1,5):
            v=f"mod(and(shr(sh,mload({992+32*k})),{B-1}),{P})"
            if k==2:v=f"addmod({v},sub({P},y0),{P})"
            lines.append(f"      out := or(out,shl({32*k},{v}))")
    else:
        lines.append(f"      let y0 := mod(and(shr(sh,mload(992)),{B-1}),{P})")
        lines.append("      let out := y0")
        lines.append(f"      for {{ let k := 1 }} lt(k,5) {{ k := add(k,1) }} {{ let v := mod(and(shr(sh,mload(add(992,shl(5,k)))),{B-1}),{P}) if eq(k,2) {{ v := addmod(v,sub({P},y0),{P}) }} out := or(out,shl(shl(5,k),v)) }}")
    lines+=["      mstore(add(128,shl(5,i)),out)","    }","  }","} }"]
    return "\n".join(lines)+"\n"
def prepare(path):
    selfcheck()
    f=frontier();emit(stage="frontier",**f)
    variants=[]
    for unroll in (False,True):
        src=generator(unroll)
        for opt in (False,True):
            variants.append(dict(name=("unrolled" if unroll else "looped")+("_opt" if opt else "_raw"),source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),compiler=dict(language="Yul",optimize=opt,optimize_runs=200,via_ir=False)))
    path.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="self-test":selfcheck()
    elif sys.argv[1]=="screen":screen(*map(Path,sys.argv[2:]))
    else:raise SystemExit("unknown mode")
