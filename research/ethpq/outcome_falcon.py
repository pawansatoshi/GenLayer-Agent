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


def assembled_source():
    """Explicit runtime, no compiler-generated constant data or forbidden opcodes."""
    op={"ADD":1,"MUL":2,"SUB":3,"LT":16,"GT":17,"EQ":20,"ISZERO":21,
        "AND":22,"OR":23,"XOR":24,"NOT":25,"SHL":27,"SHR":28,
        "CALLVALUE":52,"CALLDATALOAD":53,"CALLDATASIZE":54,
        "MLOAD":81,"MSTORE":82,"JUMP":86,"JUMPI":87,"JUMPDEST":91,
        "SWAP1":144,"RETURN":243,"REVERT":253}
    code=bytearray()
    labels={}
    refs=[]
    def emit(o): code.append(op[o])
    def push(n):
        if n==0:
            code.append(95)
        else:
            size=(n.bit_length()+7)//8
            code.append(95+size)
            code.extend(n.to_bytes(size,"big"))
    def label(name):
        labels[name]=len(code)
        emit("JUMPDEST")
    def addr(name):
        code.append(97)
        refs.append((len(code),name))
        code.extend(b"\0\0")
    def ex(v):
        if isinstance(v,int):
            push(v)
        else:
            for arg in reversed(v[1:]):
                ex(arg)
            emit(v[0])
    def load(a): return ("MLOAD",a)
    def store(a,v):
        ex(v)
        push(a)
        emit("MSTORE")
    def jump(name,cond=None):
        if cond is not None: ex(cond)
        addr(name)
        emit("JUMP" if cond is None else "JUMPI")
    def call(name,ret,v):
        addr(ret)
        ex(v)
        jump(name)
        label(ret)
    def fromstack(a):
        push(a)
        emit("MSTORE")
    # Memory slots are public and constant; EVM arithmetic is 256-bit wrapping.
    p,invalidRange,badS2,total,s,h,b,d,part=range(0,288,32)
    g,l,bias,mod,cent,e=range(288,480,32)
    masks=[480+32*i for i in range(4)]
    v,rev,tmp=608,640,672
    jump("reject",("OR",("CALLVALUE",),("OR",("LT",("CALLDATASIZE",),3076),
         ("XOR",("SHR",224,("CALLDATALOAD",0)),0x254db0af))))
    for a,n in zip((g,l,bias,mod,cent,e),(G,L,BIAS,P,CENT,E)): store(a,n)
    for a,step in zip(masks,(1,2,4,8)):
        store(a,sum(65535<<(16*i) for i in range(16) if not i&step))
    store(p,4)
    label("loop")
    store(s,("CALLDATALOAD",load(p)))
    store(h,("CALLDATALOAD",("ADD",load(p),2048)))
    store(b,("CALLDATALOAD",("ADD",load(p),1024)))
    def badslot(a): return ("AND",("OR",load(a),("ADD",("AND",load(a),load(l)),load(bias))),load(g))
    store(invalidRange,("OR",load(invalidRange),("OR",badslot(s),badslot(h))))
    store(badS2,("OR",load(badS2),badslot(b)))
    store(d,("SUB",("OR",load(h),load(g)),load(s)))
    store(d,("AND",("ADD",load(d),("MUL",("SHR",15,("AND",("NOT",load(d)),load(g))),Q)),load(l)))
    call("square","first",load(d))
    fromstack(part)
    call("square","second",("AND",load(b),load(l)))
    ex(("ADD",load(part),load(total)))
    emit("ADD")
    fromstack(total)
    store(p,("ADD",load(p),32))
    jump("loop",("LT",load(p),1028))
    jump("reject",load(invalidRange))
    store(0,("AND",("ISZERO",load(badS2)),("ISZERO",("GT",load(total),BOUND))))
    ex(("RETURN",0,32))
    label("reject")
    ex(("REVERT",0,0))
    # Function input stack: return address, packed lanes.
    label("square")
    fromstack(v)
    store(tmp,("MUL",("SHR",15,("AND",("ADD",load(v),load(cent)),load(g))),32767))
    store(v,("XOR",load(v),("AND",load(tmp),("XOR",load(v),("SUB",load(mod),load(v))))))
    store(rev,load(v))
    for a,step in zip(masks,(1,2,4,8)):
        shift=16*step
        store(tmp,("AND",("XOR",load(rev),("SHR",shift,load(rev))),load(a)))
        store(rev,("XOR",load(rev),("XOR",load(tmp),("SHL",shift,load(tmp)))))
    ex(("ADD",("SHR",224,("MUL",("AND",load(v),load(e)),("AND",("SHR",16,load(rev)),load(e)))),
        ("SHR",224,("MUL",("AND",("SHR",16,load(v)),load(e)),("AND",load(rev),load(e))))))
    emit("SWAP1")
    emit("JUMP")
    for off,name in refs: code[off:off+2]=labels[name].to_bytes(2,"big")
    if len(code)>989: raise ValueError("Explicit runtime exceeds official code cap: "+str(len(code)))
    return '// SPDX-License-Identifier: MIT\n// Falcon normalization 0x254db0af; guarded lanes and reverse dot.\nobject "FalconExplicit" { code { verbatim_0i_0o(hex"'+code.hex()+'") } }\n'


def reference_order_source():
    """Preserve the upstream ADDMOD and square expression and the order of
    reference accumulation; remove dynamic array expansion.
    """
    lane=rep(65535,32,8)
    bias=rep(65536-Q,32,8)
    carry=rep(65536,32,8)
    lines=[
      "// SPDX-License-Identifier: MIT",
      "// Scalar reference-expression ordering, derived from ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).",
      'object "FalconReferenceOrder" { code {',
      '  if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) { revert(0,0) }',
      '  let invalidRange := 0',
      '  let total := 0',
      '  for { let p := 4 } lt(p,1028) { p := add(p,32) } {',
      '    let s := calldataload(p)',
      '    let h := calldataload(add(p,2048))',
      '    invalidRange := or(invalidRange,or(bad(s),bad(h)))',
      '  }',
      f'  if and(invalidRange,{carry:#x}) {{ revert(0,0) }}',
      '  for { let p := 4 } lt(p,1028) { p := add(p,32) } {',
      '    let s := calldataload(p)',
      '    let h := calldataload(add(p,2048))',
    ]
    for k in range(16):
        sh=16*k
        s=f'and(shr({sh},s),65535)' if sh else 'and(s,65535)'
        h=f'and(shr({sh},h),65535)' if sh else 'and(h,65535)'
        lines.append(f'    total := add(total,square(addmod({h},sub(12289,{s}),12289)))')
    lines+=['  }','  let invalidS2 := 0',
            '  for { let p := 1028 } lt(p,2052) { p := add(p,32) } {',
            '    let b := calldataload(p)',
            '    invalidS2 := or(invalidS2,bad(b))']
    for k in range(16):
        sh=16*k
        v=f'and(shr({sh},b),65535)' if sh else 'and(b,65535)'
        lines.append(f'    total := add(total,square({v}))')
    lines += ['  }',f'  mstore(0,and(iszero(and(invalidS2,{carry:#x})),iszero(gt(total,{BOUND}))))',
              '  return(0,32)',
              f'  function bad(v) -> out {{ out := or(add(and(v,{lane:#x}),{bias:#x}),add(and(shr(16,v),{lane:#x}),{bias:#x})) }}',
              '  function square(v) -> out { let cond := gt(v,6144) let c := add(mul(cond,sub(12289,v)),mul(sub(1,cond),v)) out := mul(c,c) }',
              '} }']
    return "\n".join(lines)+"\n"
