"""Independent high-level Yul scheduling experiment, research only.
Triple-lane layout follows the publicly accepted PR #244 (Lord-Bogdanoff).
Uses fixed 80-bit lanes, literal-only MUL, and four deferred tower reductions.
The source model tests raw products and whole folds; neither replaces the
unmodified official EVM equivalence verifier.
"""
import json
import random
from pathlib import Path
import argparse

M = (1<<64)-1
F = (1<<128)-1
W = (1<<256)-1
T = (1<<80)-1
S = sum(1<<(80*j+8*i) for j in range(3) for i in range(8))
D = sum(255<<(80*j) for j in range(3))
R = 0x0101010101010101


def pack(a):
    l,h=a&M,a>>64
    return l|(h<<80)|((l^h)<<160)


def cl(a,b):
    out=0
    for i in range(64):
        if (a>>i)&1:
            out^=b<<i
    return out


def rawref(a,b):
    a0,a1=a&M,a>>64
    b0,b1=b&M,b>>64
    p=cl(a1,b1)
    x=cl(a0,b0)^p
    y=cl(a0^a1,b0^b1)^x^(p<<1)
    return x^(y<<128)


def raw(a,b):
    A,B=pack(a),pack(b)
    masks=[((A>>i)&S)*255 for i in range(8)]
    acc=0
    for k in (48,32,16,0):
        tile=0
        for j in range(2):
            d=((B>>(k+8*j))&D)*R
            for i,m in enumerate(masks):
                tile^=(d&m)<<(i+8*j)
        x=(tile^(tile>>80))&T
        y=(tile>>160)^x^((tile>>79)&T)
        acc=((acc<<16)^x^(y<<128))&W
    return acc


def red64(v):
    h=v>>64
    h^=(h>>63)^(h>>61)^(h>>60)
    return (v^h^(h<<1)^(h<<3)^(h<<4))&M


def red(v):
    return red64(v&F)|(red64(v>>128)<<64)


def fold(v,c,ref=False):
    if ref:
        r=list(v)
        for ch in c:
            r=[red(rawref(ch,r[i]))^r[i+1] for i in range(0,len(r),2)]
        return r[0]
    r0=red(raw(c[0],v[0]))^v[1]
    r4=red(raw(c[0],v[4]))^v[5]
    p2=raw(c[0],v[2])
    p6=raw(c[0],v[6])
    q0=red(raw(c[1],r0)^p2)^v[3]
    q4=raw(c[1],r4)^p6
    return red(raw(c[2],q0)^q4)^v[7]


def tests():
    count=0
    def check(a,b):
        nonlocal count
        if raw(a,b)!=rawref(a,b):
            raise ValueError("Raw product mismatch")
        count+=1
    for i in range(128):
        for j in range(128):
            check(1<<i,1<<j)
    rng=random.Random(698)
    for _ in range(512):
        check(rng.getrandbits(128),rng.getrandbits(128))
    for i in range(128):
        check(F^(1<<i),F)
        check(F,F^(1<<i))
    check(F,F)
    for _ in range(256):
        v=[rng.getrandbits(128) for _ in range(8)]
        c=[rng.getrandbits(128) for _ in range(3)]
        if fold(v,c)!=fold(v,c,True):
            raise ValueError("Full fold mismatch")
    return count


def xx(terms):
    if len(terms)==1:
        return terms[0]
    h=len(terms)//2
    return f"xor({xx(terms[:h])},{xx(terms[h:])})"


def source(mode):
    # Preserve the reference ABI, noncanonical rejection, and second return.
    lines=["// SPDX-License-Identifier: MIT",
           "// Upstream: leanEthereum/leanPCS, eip-draft-mulfield.md (MIT).",
           "// Triple-lane layout inspired by Lord-Bogdanoff, pq-ratchets PR #244.",
           'object "CosetTripleSchedule" { code {',
           "if lt(calldatasize(),388) { revert(0,0) }"]
    vals=[f"calldataload({4+32*i})" for i in range(12)]
    def joinor(a):
        if len(a)==1:return a[0]
        return f"or({a[0]},{joinor(a[1:])})"
    lines += [f"if or(shr(128,{joinor(vals)}),xor(shr(224,calldataload(0)),0xebfa1a74)) {{ revert(0,0) }}",
              f"mstore(32,eq({xx(vals[:8])},{vals[11]}))"]
    if mode=="memory":
        lines += [f"prepare({vals[8]})",
                  f"let r0 := xor(reduce(product({vals[0]})),{vals[1]})",
                  f"let r4 := xor(reduce(product({vals[4]})),{vals[5]})",
                  f"let p2 := product({vals[2]})",f"let p6 := product({vals[6]})",
                  f"prepare({vals[9]})","let q0 := xor(reduce(xor(product(r0),p2)),calldataload(100))",
                  "let q4 := xor(product(r4),p6)",f"prepare({vals[10]})",
                  f"mstore(0,xor(reduce(xor(product(q0),q4)),{vals[7]}))"]
        lines += ["return(0,64)","function prepare(a) {","let A := scatter(a)"]
        for i in range(8):
            lines.append(f"mstore({64+32*i},mul(and(shr({i},A),{S:#x}),255))")
        lines += ["}","function product(b) -> acc {","let B := scatter(b)"]
        masks=[f"mload({64+32*i})" for i in range(8)]
    elif mode=="stack":
        # Distinct lexical names in the outer scope, prepare returns and
        # product arguments; keep fold intermediates out of the mask stack.
        outer=",".join(f"g{i}" for i in range(8))
        returns=",".join(f"p{i}" for i in range(8))
        args=",".join(f"m{i}" for i in range(8))
        call=lambda v:f"product({v},{outer})"
        lines += [f"let {outer} := prepare({vals[8]})",
                  f"mstore(64,xor(reduce({call(vals[0])}),{vals[1]}))",
                  f"mstore(96,xor(reduce({call(vals[4])}),{vals[5]}))",
                  f"mstore(128,{call(vals[2])})",f"mstore(160,{call(vals[6])})",
                  f"{outer} := prepare({vals[9]})",
                  f"mstore(64,xor(reduce(xor({call('mload(64)')},mload(128))),{vals[3]}))",
                  f"mstore(160,xor({call('mload(96)')},mload(160)))",
                  f"{outer} := prepare({vals[10]})",
                  f"mstore(0,xor(reduce(xor({call('mload(64)')},mload(160))),{vals[7]}))",
                  "return(0,64)",f"function prepare(a) -> {returns} {{","let A := scatter(a)"]
        for i in range(8):
            lines.append(f"p{i} := mul(and(shr({i},A),{S:#x}),255)")
        lines += ["}",f"function product(b,{args}) -> acc {{","let B := scatter(b)"]
        masks=[f"m{i}" for i in range(8)]
    else:
        raise ValueError("Unknown mode")
    for k in (48,32,16,0):
        lines += ["{", f"let d := mul(and(shr({k+8},B),{D:#x}),{R:#x})"]
        terms=[f"shl({i},and(d,{m}))" if i else f"and(d,{m})" for i,m in enumerate(masks)]
        lines += [f"let t := shl(8,{xx(terms)})",
                  f"d := mul(and(shr({k},B),{D:#x}),{R:#x})",
                  f"t := xor(t,{xx(terms)})",
                  f"let x := and(xor(t,shr(80,t)),{T:#x})",
                  f"let y := xor(shr(160,t),xor(x,and(shr(79,t),{T:#x})))",
                  "acc := xor(shl(16,acc),or(x,shl(128,y)))","}"]
    lines += ["}","function scatter(a) -> p {",
              f"let l := and(a,{M:#x})","let h := shr(64,a)",
              "p := or(l,or(shl(80,h),shl(160,xor(l,h))))","}",
              "function reduce(v) -> r {",
              f"r := or(red64(and(v,{F:#x})),shl(64,red64(shr(128,v))))","}",
              "function red64(v) -> r {",
              "let h := shr(64,v)",
              "h := xor(h,xor(shr(63,h),xor(shr(61,h),shr(60,h))))",
              f"r := and(xor(v,xor(xor(h,shl(1,h)),xor(shl(3,h),shl(4,h)))),{M:#x})",
              "}","} }"]
    return "\n".join(lines)+"\n"


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--directory",type=Path,required=True)
    args=p.parse_args()
    n=tests()
    for mode in ("memory","stack"):
        (args.directory/f"triple-{mode}.yul").write_text(source(mode))
    print(json.dumps({"scope":"source_model_only","raw_product_cases":n,
                      "full_fold_cases":256,"variable_by_variable_mul":0,
                      "official_equivalence":False},sort_keys=True))


if __name__=="__main__":
    main()
