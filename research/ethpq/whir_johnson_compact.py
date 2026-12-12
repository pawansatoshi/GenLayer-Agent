"""Compact cross-round lazy matrix: shared coefficient dictionary,
in-place matrix outputs, compact ingress/egress, and register-resident diffs.
No checker or protocol changes. Public arithmetic equivalence experiment.
"""
import hashlib,json,random,sys
from pathlib import Path
try:
    from .whir_johnson_screen import P,frontier,screen,emit
    from .whir_johnson_cross_round import R,B,H,bounds,lazy,reference,selfcheck as original_check
    from .whir_johnson_kronecker_swar import generate
except ImportError:
    from whir_johnson_screen import P,frontier,screen,emit
    from whir_johnson_cross_round import R,B,H,bounds,lazy,reference,selfcheck as original_check
    from whir_johnson_kronecker_swar import generate
W=1<<256
BASE=1152
UNIT=[tuple(int(i==j) for i in range(5)) for j in range(5)]
KEYS=UNIT[:]
ROWS=[]
for k in range(5):
    row=[]
    for j in range(5):
        key=tuple(R[i+j][k] for i in range(5))
        if key not in KEYS:KEYS.append(key)
        row.append(KEYS.index(key))
    ROWS.append(row)
assert len(KEYS)==9
def add(xs):
    if not xs:return "0"
    v=xs[0]
    for x in xs[1:]:v=f"add({v},{x})"
    return v
def coeff_expr(key):
    pos=[];neg=[]
    for i,w in enumerate(key):
        if w:
            v=f"mload({BASE+32*i})"
            if abs(w)>1:v=f"mul({v},{abs(w)})"
            (pos if w>0 else neg).append(v)
    return f"sub({add(pos)},{add(neg)})" if neg else add(pos)
def selfcheck():
    original_check()
    rng=random.Random(698)
    for n in range(4096):
        l=[rng.randrange(W) for _ in range(5)]
        r=[rng.randrange(W) for _ in range(5)]
        a=[rng.randrange(P) for _ in range(5)]
        diff=[(y-x)%W for x,y in zip(l,r)]
        c=[sum(x*y for x,y in zip(a,key))%W for key in KEYS]
        expected=[(l[k]+sum(diff[j]*sum(R[i+j][k]*a[i] for i in range(5)) for j in range(5)))%W for k in range(5)]
        work=l[:]
        # In-place output is safe: all differences are saved before writes.
        for k in range(5):work[k]=(work[k]+sum(diff[j]*c[ROWS[k][j]] for j in range(5)))%W
        assert work==expected
    emit(stage="compact_math",unique_coefficients=len(KEYS),matrix_entries=25,inplace_matrix_checks=4096,peak_vector_words=20)
def generator(center,mode,unroll):
    _,_,_,bias,_,final=bounds(center)
    s=generate(True,False)
    prefix=s[:s.index("  mstore(0,calldataload(4))")]
    bad=s[s.index("  function bad("):s.index("  function spreadWord(")]
    lines=[prefix,"  mstore(0,calldataload(4)) mstore(32,calldataload(36))",
           "  let state := keccak256(0,64)",
           "  for { let i := 0 } lt(i,4) { i := add(i,1) } {",
           "    let low := mload(add(128,shl(5,i))) let high := mload(add(256,shl(5,i)))",
           "    let dest := add(512,mul(i,160))"]
    if unroll:
        for k in range(5):
            lines.append(f"    mstore(add(dest,{32*k}),or(and(shr({32*k},low),0xffffffff),shl(128,and(shr({32*k},high),0xffffffff))))")
    else:
        lines+=["    for { let k := 0 } lt(k,5) { k := add(k,1) } {",
                "      let sh := shl(5,k)",
                "      mstore(add(dest,sh),or(and(shr(sh,low),0xffffffff),shl(128,and(shr(sh,high),0xffffffff))))","    }"]
    lines+=["  }"]
    for r in range(3):
        lines += [f"  mstore(0,state) mstore(32,{r}) state := keccak256(0,64)","  loadCoeffs(state)"]
        if r==0:lines+=["  matrix(512,672)","  matrix(832,992)"]
        elif r==1:
            lines+=["  matrix(512,832)",
                    "  for { let k := 0 } lt(k,160) { k := add(k,32) } {",
                    f"    let v := add(mload(add(512,k)),{bias*(1+B)})",
                    f"    mstore(add(512,k),and(v,{B-1})) mstore(add(672,k),shr(128,v))","  }"]
        else:lines+=["  matrix(512,672)"]
    lines+=["  let folded := 0",
            "  for { let k := 0 } lt(k,160) { k := add(k,32) } {",
            f"    folded := or(folded,shl(k,mod(add(mload(add(512,k)),{final}),{P})))","  }",
            "  mstore(0,state) mstore(32,folded) mstore(0,keccak256(0,64)) mstore(64,ok) return(0,96)",bad,
            "  function loadCoeffs(challengeWord) {"]
    # Directly reduce raw challenge + H; no double modulus for centering.
    expr=f"mod(and(shr(mul(i,48),challengeWord),0xffffffffffff),{P})"
    if center:expr=f"sub(mod(add(and(shr(mul(i,48),challengeWord),0xffffffffffff),{H}),{P}),{H})"
    lines+=["    for { let i := 0 } lt(i,5) { i := add(i,1) } {",
            f"      mstore(add({BASE},shl(5,i)),{expr})","    }"]
    for i,key in enumerate(KEYS[5:],5):lines.append(f"    mstore({BASE+32*i},{coeff_expr(key)})")
    lines+=["  }","  function matrix(leftPtr,rightPtr) {"]
    for j in range(5):
        lines.append(f"    let d{j} := sub(mload(add(rightPtr,{32*j})),mload(add(leftPtr,{32*j})))")
    if mode=="register":
        # Five live difference registers; load coefficient dictionary on demand.
        for k,row in enumerate(ROWS):
            terms=[f"mul(d{j},mload({BASE+32*c}))" for j,c in enumerate(row)]
            lines.append(f"    mstore(add(leftPtr,{32*k}),{add([f'mload(add(leftPtr,{32*k}))']+terms)})")
    else:
        # Reuse one shared five-term routine; differences stored over dead RHS.
        for j in range(5):lines.append(f"    mstore(add(rightPtr,{32*j}),d{j})")
        for k,row in enumerate(ROWS):
            args=",".join(str(BASE+32*c) for c in row)
            lines.append(f"    mstore(add(leftPtr,{32*k}),add(mload(add(leftPtr,{32*k})),dot(rightPtr,{args})))")
        lines+=["  }","  function dot(dp,c0,c1,c2,c3,c4) -> out {"]
        terms=[f"mul(mload(add(dp,{32*j})),mload(c{j}))" for j in range(5)]
        lines.append(f"    out := {add(terms)}")
    return "\n".join(lines+["  }","} }"])+"\n"
def prepare(path):
    selfcheck()
    f=frontier();emit(stage="frontier",**f)
    variants=[]
    for center in (False,True):
        for mode in ("register","shared_dot"):
            for unroll in (False,True):
                src=generator(center,mode,unroll)
                for opt in (False,True):
                    variants.append(dict(name=f"compact_{mode}_c{int(center)}_u{int(unroll)}_{'opt' if opt else 'raw'}",source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),compiler=dict(language="Yul",optimize=opt,optimize_runs=200,via_ir=False)))
    path.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="screen":screen(*map(Path,sys.argv[2:]))
    elif sys.argv[1]=="self-test":selfcheck()
    else:raise SystemExit("unknown mode")
