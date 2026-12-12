"""Second Kronecker pass: amortized challenge split, SWAR spread and lazy checksum.
Public defensive arithmetic only; no acceptance or verifier modification.
"""
import hashlib,json,random,sys
from pathlib import Path
try:
    from .whir_johnson_screen import P,frontier,screen,emit
    from .whir_johnson_kronecker import B,M,MASK,BIAS,pack,reference
except ImportError:
    from whir_johnson_screen import P,frontier,screen,emit
    from whir_johnson_kronecker import B,M,MASK,BIAS,pack,reference
W=1<<256
P32=sum(P<<(32*i) for i in range(5))
P51=pack([P]*5)
L32=sum(0x7fffffff<<(32*i) for i in range(5))
GUARD=sum((2**31-P)<<(32*i) for i in range(5))
EVEN=sum(0xffffffff<<(32*i) for i in (0,2,4))
ODD=sum(0xffffffff<<(32*i) for i in (0,2))
def mask(positions,width=32):return sum(((1<<width)-1)<<i for i in positions)
# Three disjoint relocations; no arithmetic carries, shifts preserve all bits.
STAGES=[(mask([0,32,64,96]),mask([128]),76),
        (mask([0,32,204]),mask([64,96]),38),
        (mask([0,102,204]),mask([32,134]),19)]
def spread(w):
    for keep,move,s in STAGES:w=(w&keep)|((w&move)<<s)
    return w
def encode32(v):return sum(x<<(32*i) for i,x in enumerate(v))
def split(a):
    hi=[(x+32768)>>16 for x in a];lo=[x-(y<<16) for x,y in zip(a,hi)]
    return M+pack(lo),M+pack(hi)
def product(a,l,r):
    delta=encode32(r)+P32-encode32(l)
    d=M+spread(delta)-P51
    u,v=split(a)
    assert 0<=d<W and 0<=u<W and 0<=v<W
    x=(u*d+BIAS)%M;y=(v*d+BIAS)%M
    return [(l[i]+((x>>(51*i))&MASK)+(((y>>(51*i))&MASK)<<16))%P for i in range(5)]
def selfcheck():
    rng=random.Random(698)
    for j in range(160):
        assert spread(1<<j)==1<<(51*(j//32)+j%32)
    def elem():return [rng.randrange(P) for _ in range(5)]
    for _ in range(16384):
        a,l,r=elem(),elem(),elem()
        assert product(a,l,r)==reference(a,l,r)
    for _ in range(1024):
        a=[elem() for _ in range(8)]
        words=list(map(encode32,a))
        e=sum(w&EVEN for w in words);o=sum((w>>32)&ODD for w in words)
        s=[((e if i%2==0 else o)>>(64*(i//2)))&((1<<64)-1) for i in range(5)]
        assert [v%P for v in s]==[sum(x[i] for x in a)%P for i in range(5)]
        ref=a[:]
        for n in (4,2,1):
            c=elem();a=[product(c,a[2*i],a[2*i+1]) for i in range(n)]
            ref=[reference(c,ref[2*i],ref[2*i+1]) for i in range(n)]
            assert a==ref
    assert 8*(P-1)<1<<64
    assert max(2*P-1,P)<1<<32
    assert M+spread(encode32([2*P-1]*5))<W
    emit(stage="swar_kronecker_math",spread_bit_checks=160,fold_checks=16384,full_round_checks=1024,checksum_checks=1024,challenge_split_per_round=True)
def generate(unroll_rounds,unroll_io):
    # All valid inputs and exact return bytes follow pinned reference.
    lines=["// SPDX-License-Identifier: MIT","// WHIR research, public reference MuncleUscles/pq-ratchets.",
           'object "WhirSwarQuotient" { code {',
           '  if or(callvalue(),or(lt(calldatasize(),356),xor(shr(224,calldataload(0)),0xdebe7441))) { revert(0,0) }',
           '  let claim := calldataload(324)',
           '  let flags := bad(claim) let se := 0 let so := 0']
    def ingest(k,offset):
        return [f'  {{ let w := calldataload({offset})',
                '    flags := or(flags,bad(w))',
                f'    se := add(se,and(w,{EVEN})) so := add(so,and(shr(32,w),{ODD}))',
                f'    mstore(add(128,shl(5,{k})),w) }}']
    if unroll_io:
        for i in range(8):lines+=ingest(i,68+32*i)
    else:
        lines+=['  for { let i := 0 } lt(i,8) { i := add(i,1) } {']+ingest('i','add(68,shl(5,i))')+['  }']
    lines+=['  if flags { revert(0,0) }','  let ok := 1']
    for k in range(5):
        s='se' if k%2==0 else 'so'
        lines.append(f'  ok := and(ok,eq(and(shr({32*k},claim),0xffffffff),mod(and(shr({64*(k//2)},{s}),0xffffffffffffffff),{P})))')
    lines+=['  mstore(0,calldataload(4)) mstore(32,calldataload(36))','  let state := keccak256(0,64)']
    def roundcode(r,n):
        return [f'  mstore(0,state) mstore(32,{r}) state := keccak256(0,64)',
                '  { let alo,ahi := challengeSplit(state)',
                f'    for {{ let j := 0 }} lt(j,{n}) {{ j := add(j,1) }} {{',
                '      let addr := add(128,shl(6,j))',
                '      mstore(add(128,shl(5,j)),foldOne(alo,ahi,mload(addr),mload(add(addr,32))))',
                '    }','  }']
    if unroll_rounds:
        for r,n in enumerate((4,2,1)):lines+=roundcode(r,n)
    else:
        lines+=['  let width := 8','  for { let r := 0 } lt(r,3) { r := add(r,1) } {','    width := shr(1,width)']+roundcode('r','width')+['  }']
    lines+=['  let folded := mload(128)','  mstore(0,state) mstore(32,folded) mstore(0,keccak256(0,64)) mstore(64,ok) return(0,96)',
            f'  function bad(w) -> x {{ x := and(or(w,add(and(w,{L32}),{GUARD})),not({L32})) }}',
            '  function spreadWord(w) -> z { z := w']
    for keep,move,s in STAGES:
        lines.append(f'    z := or(and(z,{keep}),shl({s},and(z,{move})))')
    lines+=['  }',f'  function challengeSplit(challengeWord) -> alo,ahi {{ alo := {M} ahi := {M}']
    for k in range(5):
        lines+=['    {',f'      let x := mod(and(shr({48*k},challengeWord),0xffffffffffff),{P})',
                f'      alo := add(alo,shl({51*k},signextend(1,x)))',
                f'      ahi := add(ahi,shl({51*k},shr(16,add(x,32768))))','    }']
    lines+=['  }','  function foldOne(alo,ahi,lft,rgt) -> result {',
            f'    let d := sub(add({M},spreadWord(sub(add(rgt,{P32}),lft))),{P51})',
            f'    let u := addmod(mulmod(alo,d,{M}),{BIAS},{M})',
            f'    let v := addmod(mulmod(ahi,d,{M}),{BIAS},{M})']
    for k in range(5):
        lines.append(f'    result := or(result,shl({32*k},mod(add(and(shr({32*k},lft),0xffffffff),add(and(shr({51*k},u),{MASK}),shl(16,and(shr({51*k},v),{MASK})))),{P})))')
    return "\n".join(lines+['  }','} }'])+"\n"
def prepare(path):
    selfcheck()
    f=frontier();emit(stage="frontier",**f)
    variants=[]
    for r,i in ((False,False),(True,False),(True,True),(False,True)):
        src=generate(r,i)
        for opt in (True,False):
            variants.append(dict(name=f"swar_r{int(r)}_i{int(i)}_{'opt' if opt else 'raw'}",source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),compiler=dict(language="Yul",optimize=opt,optimize_runs=200,via_ir=False)))
    path.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="screen":screen(*map(Path,sys.argv[2:]))
    elif sys.argv[1]=="self-test":selfcheck()
    else:raise SystemExit("unknown mode")
