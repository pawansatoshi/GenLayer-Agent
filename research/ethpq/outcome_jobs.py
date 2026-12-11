"""Reviewed, network-free research hypotheses. Not an eligibility or credit claim."""
from collections import Counter
import random

WORD = (1 << 256) - 1
M64 = (1 << 64) - 1
REPEAT = sum(1 << k for k in range(0, 64, 4))
PAIR = M64 | M64 << 128
FIELD = (1 << 18) - 1
Q = 8380417
GAMMA = 1 << 17
COSET = "leanpcs-gf128-mulfield-coset8-evm"
PACKED = "mldsa-unpackz256-packed-evm"
# Different targets and architectures; no replays of the timed-out radix MUL.
JOBS = {"packed-interleave-v1": PACKED, "coset-constant-broadcast-v1": COSET}


def clmul_reference(a, b):
    value = 0
    for i in range(64):
        if a >> i & 1:
            value ^= b << i
    return value


def coset_broadcast(a, b):
    masks = [((a >> i & REPEAT) * 15) for i in range(4)]
    masks = [m | m << 128 for m in masks]
    result = 0
    for offset in range(60, -1, -4):
        copies = ((b >> offset) & (15 | 15 << 128)) * REPEAT
        result <<= 4
        for i, m in enumerate(masks):
            result ^= (copies & m) << i
    return result & WORD


def coset_source():
    # Every MUL has one literal operand, including the broadcast.
    return f"""function pcl(a, B) -> acc {{
      let b := shr(64, B)
      let m0 := mul(and(a, {REPEAT:#x}), 15)
      let m1 := mul(and(shr(1, a), {REPEAT:#x}), 15)
      let m2 := mul(and(shr(2, a), {REPEAT:#x}), 15)
      let m3 := mul(and(shr(3, a), {REPEAT:#x}), 15)
      m0 := or(m0, shl(128, m0))
      m1 := or(m1, shl(128, m1))
      m2 := or(m2, shl(128, m2))
      m3 := or(m3, shl(128, m3))
      for {{ let k := 64 }} k {{ }} {{
        k := sub(k, 4)
        let d := mul(and(shr(k, b), {(15 | 15 << 128):#x}), {REPEAT:#x})
        acc := xor(shl(4, acc), xor(and(d, m0), shl(1, xor(and(d, m1), shl(1, xor(and(d, m2), shl(1, and(d, m3))))))))
      }}
    }}"""


def reverse_stages():
    return [(8 << i, sum(255 << (8*j) for j in range(32) if not j & (1 << i)))
            for i in range(5)]


def spread_stages():
    positions = [18*i for i in range(8)]
    stages = []
    for n in (4, 2, 1):
        keep = sum(FIELD << p for i,p in enumerate(positions) if not i & n)
        move = sum(FIELD << p for i,p in enumerate(positions) if i & n)
        stages.append((14*n, keep, move))
        positions = [p + (14*n if i & n else 0) for i,p in enumerate(positions)]
    if positions != list(range(0, 256, 32)):
        raise ValueError("Invalid spread")
    return stages


def interleave_stages():
    # [b2,b1,b0] -> [b0,b1,b2] -> [b1,b0,b2].
    return [(32*((1<<hi)-(1<<lo)),
             sum(0xffffffff << (32*i) for i in range(8) if not i & (1<<hi) and i & (1<<lo)))
            for hi,lo in ((2,0),(2,1))]


def swap(word, shift, mask):
    t = (word ^ (word >> shift)) & mask
    return word ^ t ^ (t << shift)


def route(raw):
    word = int.from_bytes(raw + bytes(14), "big")
    for shift,mask in reverse_stages():
        word = swap(word,shift,mask)
    for shift,keep,move in spread_stages():
        word = (word & keep) | ((word & move) << shift)
    for shift,mask in interleave_stages():
        word = swap(word,shift,mask)
    return word


def paired(n):
    return sum(n << (32*i) for i in range(8))


SIGN = paired(1 << 31)
BASE = paired((1 << 31)+GAMMA)
RUN = paired(8191)
RESIDUES = paired((1 << 23)-1)
EVEN = sum(((1 << 23)-1) << (64*i) for i in range(4))
LOW18 = paired(FIELD)
BIAS = paired((1 << 31)-157)
PLUS78 = paired(78)


def packed_decode(raw):
    value = route(raw)
    centered = BASE - value
    residues = (centered - ((centered >> 18) & RUN)) & RESIDUES
    norm = (((value + PLUS78) & LOW18) + BIAS) & SIGN
    return residues & EVEN, (residues >> 32) & EVEN, norm == SIGN


def packed_reference(raw):
    value = int.from_bytes(raw, "little")
    fields = [(value >> (18*i)) & FIELD for i in range(8)]
    z = [(GAMMA-f)%Q for f in fields]
    return (sum(z[i] << (64*i) for i in range(4)),
            sum(z[i+4] << (64*i) for i in range(4)),
            all(79 <= f <= 262065 for f in fields))


def packed_source():
    lines = [
        "// SPDX-License-Identifier: MIT",
        "// Independent routing hypothesis against ZKNoxHQ/ETHDILITHIUM",
        "// f85ca80c446c2d59fcd68b5efe565275599bb1f9 (MIT).",
        'object "InterleavedResponse" { code {',
        '  if or(callvalue(), or(lt(calldatasize(), 2308), xor(shr(224, calldataload(0)), 0x7bdef709))) { revert(0,0) }',
        f'  let ok := {SIGN:#x}',
        '  for { let p := 4 let dst := 0 } lt(p,2308) { p := add(p,18) dst := add(dst,64) } {',
        '    let v := calldataload(p)',
    ]
    # Only the first 18 bytes are selected by the spread stages.
    for shift,mask in reverse_stages():
        lines.append(f'    {{ let t := and(xor(v, shr({shift},v)), {mask:#x}) v := xor(v,xor(t,shl({shift},t))) }}')
    for shift,keep,move in spread_stages():
        lines.append(f'    v := or(and(v,{keep:#x}),shl({shift},and(v,{move:#x})))')
    for shift,mask in interleave_stages():
        lines.append(f'    {{ let t := and(xor(v,shr({shift},v)),{mask:#x}) v := xor(v,xor(t,shl({shift},t))) }}')
    lines += [
        f'    ok := and(ok,add(and(add(v,{PLUS78:#x}),{LOW18:#x}),{BIAS:#x}))',
        f'    let w := sub({BASE:#x},v)',
        f'    w := sub(w,and(shr(18,w),{RUN:#x}))',
        f'    mstore(dst,and(w,{EVEN:#x}))',
        f'    mstore(add(dst,32),and(shr(32,w),{EVEN:#x}))',
        '  }', f'  mstore(8192,eq(ok,{SIGN:#x}))', '  return(0,8224)', '} }',
    ]
    return "\n".join(lines)+"\n"


def selfcheck(job):
    rng = random.Random(698)
    if job == "coset-constant-broadcast-v1":
        lanes = (*range(64),*range(128,192))
        cases = [(1<<i,1<<j) for i in range(64) for j in lanes]
        cases += [(M64,PAIR),(0,PAIR),(M64,0)]
        cases += [(rng.getrandbits(64),rng.getrandbits(64)|rng.getrandbits(64)<<128)
                  for _ in range(512)]
        for a,b in cases:
            if coset_broadcast(a,b) != clmul_reference(a,b):
                raise ValueError("Coset mismatch")
        return len(cases)
    if job == "packed-interleave-v1":
        # Exhaustively check both the canonicalization and norm identity.
        for f in range(1<<18):
            w = (1<<31)+GAMMA-f
            z = (w-((w>>18)&8191)) & ((1<<23)-1)
            good = bool((((f+78)&FIELD)+((1<<31)-157)) & (1<<31))
            if z != (GAMMA-f)%Q or good != (79<=f<=262065):
                raise ValueError("Packed lane identity mismatch")
        cases = [0,(1<<144)-1] + [1<<i for i in range(144)]
        cases += [rng.getrandbits(144) for _ in range(512)]
        cases += [sum(f<<(18*i) for i in range(8)) for f in (78,79,131072,131073,262065,262066)]
        for value in cases:
            raw = value.to_bytes(18,"little")
            if packed_decode(raw) != packed_reference(raw):
                raise ValueError("Packed decoder mismatch")
        return len(cases)+(1<<18)
    raise ValueError("Unknown reviewed job")


# Bounded synthesis grammar: only reviewed arithmetic transformations, not
# execution of model-generated Python, shell, or upstream instructions.
# The IDs are stable across restarts; a changed algorithm requires a new ID.
VARIANTS = {}
for width in (2,4,8):
    for unroll in (2,4,8):
        if 64 % (width*unroll) == 0:
            name = f"coset-horner-w{width}-u{unroll}-v2"
            VARIANTS[name] = (COSET,width,unroll,True)
for batch in (2,4,8,16):
    name = f"packed-route-u{batch}-v2"
    VARIANTS[name] = (PACKED,0,batch,True)
JOBS.update({name:cfg[0] for name,cfg in VARIANTS.items()})


def generalized_broadcast(a,b,width):
    spread=sum(1<<k for k in range(0,64,width))
    digit=(1<<width)-1
    masks=[((a>>i)&spread)*digit for i in range(width)]
    masks=[m|m<<128 for m in masks]
    result=0
    for offset in range(64-width,-1,-width):
        copies=((b>>offset)&(digit|digit<<128))*spread
        result <<= width
        for i,m in enumerate(masks):
            result ^= (copies&m)<<i
    return result&WORD


def nested_xor(terms):
    if len(terms)==1:
        return terms[0]
    mid=len(terms)//2
    return f"xor({nested_xor(terms[:mid])}, {nested_xor(terms[mid:])})"


def generated_coset(width,unroll):
    spread=sum(1<<k for k in range(0,64,width))
    digit=(1<<width)-1
    lines=["function pcl(a, B) -> acc {","  let b := shr(64, B)"]
    for i in range(width):
        lines += [f"  let m{i} := mul(and(shr({i},a),{spread:#x}),{digit:#x})",
                  f"  m{i} := or(m{i},shl(128,m{i}))"]
    lines += [f"  for {{ let k := 64 }} k {{ }} {{",f"    k := sub(k,{width*unroll})"]
    for step in range(unroll):
        offset=width*(unroll-1-step)
        shift=f"add(k,{offset})" if offset else "k"
        terms=[f"shl({i},and(d,m{i}))" if i else "and(d,m0)" for i in range(width)]
        lines += [f"    {{ let d := mul(and(shr({shift},b),{(digit|digit<<128):#x}),{spread:#x})",
                  f"      acc := xor(shl({width},acc),{nested_xor(terms)}) }}"]
    lines += ["  }","}"]
    return "\n".join(lines)+"\n"


def generated_packed(batch):
    # Keep each group's entire reviewed arithmetic body unchanged. Hoist only
    # the independent input/output addresses and the loop increment.
    source=packed_source()
    head,body=source.split("    let v := calldataload(p)",1)
    body,tail=body.split("\n  }",1)
    head=head.replace("p := add(p,18) dst := add(dst,64)",
                      f"p := add(p,{18*batch}) dst := add(dst,{64*batch})")
    lines=[head]
    for group in range(batch):
        p=f"add(p,{18*group})" if group else "p"
        dst=f"add(dst,{64*group})" if group else "dst"
        block="    let v := calldataload(p)"+body
        block=block.replace("calldataload(p)",f"calldataload({p})")
        block=block.replace("mstore(dst,",f"mstore({dst},")
        block=block.replace("add(dst,32)",f"add({dst},32)")
        lines += ["    {\n"+block+"\n    }\n"]
    return "".join(lines)+"  }"+tail


PACKED8_FULL = "falcon-packed-scalar8-v6"
PACKED8_SOURCE_SHA = "a2b1b3a38bbc6549cdc3054cc7563132535fec8da08012de5d1c8babb82411e1"
PACKED8_BYTECODE_SHA = "2c97c95dbd5b60179b2b12c510d482526bb234b5f9adc09d4686adf58de6bb98"


def candidate_source(name):
    if name == PACKED8_FULL:
        import hashlib
        from .falcon_proof_diagnostics import compact_source
        source = compact_source("packed8")
        if hashlib.sha256(source.encode()).hexdigest() != PACKED8_SOURCE_SHA:
            raise ValueError("Packed8 source differs from screened candidate")
        return source, False
    if name in FALCON_JOBS or name in FALCON_LONG:
        from . import outcome_falcon
        method={**FALCON_JOBS,**FALCON_LONG}[name]
        return (outcome_falcon.assembled_source() if method=="asm" else outcome_falcon.reference_order_source() if method=="reference-order" else outcome_falcon.source(method)),False
    if name=="coset-constant-broadcast-v1":
        return coset_source(),False
    if name=="packed-interleave-v1":
        return packed_source(),False
    target,width,unroll,optimize=VARIANTS[name]
    return (generated_coset(width,unroll) if target==COSET else generated_packed(unroll)),optimize


def candidate_selfcheck(name):
    if name == PACKED8_FULL:
        from . import outcome_falcon
        from .falcon_proof_diagnostics import compact_selfcheck
        return outcome_falcon.check("scalar") + compact_selfcheck()
    if name in FALCON_JOBS or name in FALCON_LONG:
        from . import outcome_falcon
        method={**FALCON_JOBS,**FALCON_LONG}[name]
        return outcome_falcon.check("dot" if method=="asm" else "scalar" if method=="reference-order" else method)
    if name not in VARIANTS:
        return selfcheck(name)
    target,width,unroll,_=VARIANTS[name]
    if target==PACKED:
        if 128%unroll:
            raise ValueError("Batch does not partition the full input")
        return selfcheck("packed-interleave-v1")
    if 64%(width*unroll):
        raise ValueError("Horner schedule does not cover all digits")
    rng=random.Random(698)
    vectors=[(1<<i,1<<k) for i in range(64) for k in (*range(64),*range(128,192))]
    vectors += [(M64,PAIR),(0,PAIR),(M64,0)]
    vectors += [(rng.getrandbits(64),rng.getrandbits(64)|rng.getrandbits(64)<<128) for _ in range(512)]
    for a,b in vectors:
        if generalized_broadcast(a,b,width)!=clmul_reference(a,b):
            raise ValueError("Generated Horner kernel mismatch")
    return len(vectors)

# Active Epoch 3A target; independent from the retired packed ML-DSA target.
FALCON="ethfalcon-normalize512-evm"
FALCON_JOBS={"falcon-explicit-reverse-dot-v3":"asm","falcon-guarded-reverse-dot-v3":"dot"}
# The scalar candidate is a separate proof-friendly diagnostic, not an additional rung.
FALCON_LONG={PACKED8_FULL:"packed8","falcon-scalar-centered-v4":"scalar","falcon-guarded-reverse-dot-v3":"dot","falcon-reference-order-v5":"reference-order"}
JOBS.update({name:FALCON for name in FALCON_JOBS})
