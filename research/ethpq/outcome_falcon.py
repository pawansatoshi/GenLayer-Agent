"""Packed Falcon norm: independent guarded lanes and reverse-dot squares.
Research only; complete official checker and current threshold are mandatory.
"""
import random
Q=12289
N=16
WORD=(1<<256)-1
def rep(value,stride=16,count=16):
    return sum(value<<(stride*i) for i in range(count))
G=rep(32768)
L=rep(32767)
P=rep(Q)
BIAS=rep(32768-Q)
CENT=rep(32768-6145)
E=rep(65535,32,8)
BOUND=34034726

def lanes(x):
    return [(x>>(16*i))&65535 for i in range(16)]

def pack(xs):
    return sum(x<<(16*i) for i,x in enumerate(xs))

def bad(x):
    return (x|((x&L)+BIAS))&G

def difference(h,s):
    d=(h|G)-s
    return (d+(((~d)&G)>>15)*Q)&L

def magnitude(v):
    mask=((((v+CENT)&G)>>15)*32767)
    return v^(mask&(v^(P-v)))

def reverse(w):
    for step in (1,2,4,8):
        mask=rep(65535,16,16)
        mask=sum(65535<<(16*i) for i in range(16) if not i&step)
        x=(w^(w>>(16*step)))&mask
        w^=x^(x<<(16*step))
    return w

def dot(w):
    rev=reverse(w)
    return (((w&E)*((rev>>16)&E))>>224&0xffffffff)+((((w>>16)&E)*(rev&E))>>224&0xffffffff)

def scalar(w):
    return sum(x*x for x in lanes(w))

def norm(h,s,b,method):
    if bad(h)|bad(s):
        return None
    if bad(b):
        return False
    square=dot if method=="dot" else scalar
    return square(magnitude(difference(h,s)))+square(magnitude(b))

def reference(h,s,b):
    hs,ss,bs=map(lanes,(h,s,b))
    if any(x>=Q for x in hs+ss):
        return None
    if any(x>=Q for x in bs):
        return False
    vals=[(a-z)%Q for a,z in zip(hs,ss)]+bs
    return sum(min(x,Q-x)**2 for x in vals)

def check(method):
    for x in range(65536):
        v=rep(x)
        if bool(bad(v))!=(x>=Q):
            raise ValueError("Packed range check")
        if x<Q:
            if magnitude(v)!=rep(min(x,Q-x)):
                raise ValueError("Packed centering")
            for z in (0,6144,6145,Q-1):
                if difference(v,rep(z))!=rep((x-z)%Q):
                    raise ValueError("Packed difference")
    rng=random.Random(698)
    vectors=[(0,0,0),(rep(Q-1),0,rep(6144)),(0,rep(Q-1),rep(Q-1))]
    for i in range(16):
        for x in (6144,6145,12288,12289,32768,65535):
            vectors.extend(((x<<(16*i),0,0),(0,x<<(16*i),0),(0,0,x<<(16*i))))
    for _ in range(1024):
        vectors.append(tuple(pack([rng.randrange(Q) for _ in range(16)]) for _ in range(3)))
    for h,s,b in vectors:
        a=norm(h,s,b,method)
        z=reference(h,s,b)
        if type(a)!=type(z) or a!=z:
            raise ValueError("Falcon norm mismatch")
    return 65536+len(vectors)

def source(method):
    lines=[
        "// SPDX-License-Identifier: MIT",
        "// Upstream ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).",
        "// Research hypothesis: guarded 16-bit centering; packed reverse-dot or scalar squares.",
        'object "FalconGuardedNorm" { code {',
        '  if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) { revert(0,0) }',
        '  let invalidRange := 0',
        '  let badS2 := 0',
        '  let total := 0',
        '  for { let p := 4 } lt(p,1028) { p := add(p,32) } {',
        '    let s := calldataload(p)',
        '    let h := calldataload(add(p,2048))',
        '    let b := calldataload(add(p,1024))',
        '    invalidRange := or(invalidRange,or(bad(s),bad(h)))',
        '    badS2 := or(badS2,bad(b))',
        f'    let d := sub(or(h,{G:#x}),s)',
        f'    d := and(add(d,mul(shr(15,and(not(d),{G:#x})),{Q})),{L:#x})',
        f'    total := add(total,add(square(mag(d)),square(mag(and(b,{L:#x})))))',
        '  }',
        '  if invalidRange { revert(0,0) }',
        f'  mstore(0,and(iszero(badS2),iszero(gt(total,{BOUND}))))',
        '  return(0,32)',
        f'  function bad(v) -> out {{ out := and(or(v,add(and(v,{L:#x}),{BIAS:#x})),{G:#x}) }}',
        f'  function mag(v) -> out {{ let m := mul(shr(15,and(add(v,{CENT:#x}),{G:#x})),32767) out := xor(v,and(m,xor(v,sub({P:#x},v)))) }}',
        '  function square(v) -> out {'
    ]
    if method=="dot":
        lines.append('    let rev := v')
        for step in (1,2,4,8):
            mask=sum(65535<<(16*i) for i in range(16) if not i&step)
            lines.append(f'    {{ let t := and(xor(rev,shr({16*step},rev)),{mask:#x}) rev := xor(rev,xor(t,shl({16*step},t))) }}')
        lines += [
            f'    out := add(shr(224,mul(and(v,{E:#x}),and(shr(16,rev),{E:#x}))),shr(224,mul(and(shr(16,v),{E:#x}),and(rev,{E:#x}))))'
        ]
    elif method=="scalar":
        for k in range(16):
            lines.append(f'    {{ let x := and(shr({16*k},v),65535) out := add(out,mul(x,x)) }}')
    else:
        raise ValueError("Unknown norm method")
    lines += ['  }','} }']
    return "\n".join(lines)+"\n"
