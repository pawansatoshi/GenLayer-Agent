"""WHIR quintic Kronecker quotient encoding, defensive public arithmetic.

Two balanced 16-bit digits per signed difference, radix 2^51. The
evaluation homomorphism sends X^5+X^2-1 to the integer modulus M.
Positive field-zero bias makes the residue's five radix digits exact.
No changes to reference semantics or official checker.
"""
import hashlib,json,random,sys
from pathlib import Path
try:
    from .whir_johnson_screen import P,frontier,source,screen,emit
    from .whir_johnson_bilinear import R
except ImportError:
    from whir_johnson_screen import P,frontier,source,screen,emit
    from whir_johnson_bilinear import R
B=1<<51
M=B**5+B**2-1
W=1<<256
MASK=B-1
NORM=[sum(abs(R[i+j][k]) for i in range(5) for j in range(5)) for k in range(5)]
BOUND=max(NORM)*(P-1)*32768
C=(BOUND//P+1)*P
def pack(a):return sum(x*B**i for i,x in enumerate(a))
BIAS=pack([C]*5)
assert NORM==[6,5,10,8,7]
assert 0<M<W and C%P==0 and BOUND<C and C+BOUND<B
assert 2*((P-1)//65536+1)<=65536
assert M+32768*sum(B**i for i in range(5))<W
assert M-32768*sum(B**i for i in range(5))>0
def reference(a,l,r):
    t=[0]*9
    for i in range(5):
        for j in range(5):t[i+j]+=a[i]*(r[j]-l[j])
    for k in range(8,4,-1):t[k-5]+=t[k];t[k-3]-=t[k]
    return [(t[i]+l[i])%P for i in range(5)]
def candidate(a,l,r):
    d=[x-y for x,y in zip(r,l)]
    hi=[(x+32768)>>16 for x in d]
    lo=[x-(y<<16) for x,y in zip(d,hi)]
    assert all(-32768<=x<=32767 for x in lo)
    assert all(-32768<=x<=32767 for x in hi)
    x=pack(a)
    u=(x*(M+pack(lo))+BIAS)%M
    v=(x*(M+pack(hi))+BIAS)%M
    return [(l[i]+((u>>(51*i))&MASK)+(((v>>(51*i))&MASK)<<16))%P for i in range(5)]
def selfcheck():
    # Exact homomorphism for all 25 basis pairs.
    for i in range(5):
        for j in range(5):
            assert (B**(i+j)-pack(R[i+j]))%M==0
    rng=random.Random(698)
    vec=[[0]*5,[P-1]*5,[32768]*5,[65535]*5]+[[int(i==j)*(P-1) for i in range(5)] for j in range(5)]
    def elem():return [rng.randrange(P) for _ in range(5)]
    n=0
    for a in vec:
        for l in vec:
            for r in vec:
                assert reference(a,l,r)==candidate(a,l,r);n+=1
    for _ in range(16384):
        a,l,r=elem(),elem(),elem()
        assert reference(a,l,r)==candidate(a,l,r);n+=1
    for _ in range(1024):
        x=[elem() for _ in range(8)];y=x[:]
        for width in (4,2,1):
            a=elem()
            x=[candidate(a,x[2*i],x[2*i+1]) for i in range(width)]
            y=[reference(a,y[2*i],y[2*i+1]) for i in range(width)]
            assert x==y
    # Negative controls for sign/borrow and modulus choice.
    assert (B**5+B**2-1)%M==0
    assert (B**5+B**2-1)%(M+1)!=0
    assert candidate([1,0,0,0,0],[1,0,0,0,0],[0]*5)==[0]*5
    emit(stage="kronecker_math",basis_checks=25,fold_checks=n,three_round_checks=1024,
         modulus_bits=M.bit_length(),radix_bits=51,max_signed_coefficient=BOUND,
         digit_bias=C,max_biased_digit=C+BOUND,variable_mulmod=2,negative_controls=2)
def generator(unroll):
    base=source("scalar")
    a=base[:base.index("  let width := 8")]
    tail=base[base.index("  let folded :="):base.index("  function minus(")]
    lines=[a,"  let width := 8",
           "  for { let r := 0 } lt(r,3) { r := add(r,1) } {",
           "    mstore(0,state) mstore(32,r) state := keccak256(0,64)",
           "    let alpha := 0"]
    for k in range(5):
        lines.append(f"    alpha := or(alpha,shl({51*k},mod(and(shr({48*k},state),0xffffffffffff),{P})))")
    lines+=["    width := shr(1,width)",
            "    for { let j := 0 } lt(j,width) { j := add(j,1) } {",
            "      let addr := add(128,shl(6,j))",
            "      mstore(add(128,shl(5,j)),interpolate(alpha,mload(addr),mload(add(addr,32))))",
            "    }","  }",tail,
            "  function interpolate(challenge,lft,rgt) -> result {",
            f"    let lo := {M} let hi := {M}"]
    if unroll:
        for k in range(5):
            lines+=["    {",f"      let d := sub(lane(rgt,{k}),lane(lft,{k}))",
                    f"      lo := add(lo,shl({51*k},signextend(1,d)))",
                    f"      hi := add(hi,shl({51*k},sar(16,add(d,32768))))","    }"]
    else:
        lines+=["    for { let k := 0 } lt(k,5) { k := add(k,1) } {",
                "      let d := sub(lane(rgt,k),lane(lft,k)) let sh := mul(k,51)",
                "      lo := add(lo,shl(sh,signextend(1,d)))",
                "      hi := add(hi,shl(sh,sar(16,add(d,32768))))","    }"]
    lines += [f"    lo := addmod(mulmod(challenge,lo,{M}),{BIAS},{M})",
              f"    hi := addmod(mulmod(challenge,hi,{M}),{BIAS},{M})"]
    if unroll:
        for k in range(5):
            lines.append(f"    result := or(result,shl({32*k},mod(add(lane(lft,{k}),add(and(shr({51*k},lo),{MASK}),shl(16,and(shr({51*k},hi),{MASK})))),{P})))")
    else:
        lines += ["    for { let k := 0 } lt(k,5) { k := add(k,1) } {",
                  "      let sh := mul(k,51)",
                  f"      let v := mod(add(lane(lft,k),add(and(shr(sh,lo),{MASK}),shl(16,and(shr(sh,hi),{MASK})))),{P})",
                  "      result := or(result,shl(shl(5,k),v))","    }"]
    return "\n".join(lines+["  }","} }"])+"\n"
def prepare(path):
    selfcheck()
    f=frontier();emit(stage="frontier",**f)
    variants=[]
    for unroll in (False,True):
        src=generator(unroll)
        for opt in (False,True):
            variants.append(dict(name=("kronecker_unrolled" if unroll else "kronecker_looped")+("_opt" if opt else "_raw"),source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),compiler=dict(language="Yul",optimize=opt,optimize_runs=200,via_ir=False)))
    path.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="self-test":selfcheck()
    elif sys.argv[1]=="screen":screen(*map(Path,sys.argv[2:]))
    else:raise SystemExit("unknown mode")
