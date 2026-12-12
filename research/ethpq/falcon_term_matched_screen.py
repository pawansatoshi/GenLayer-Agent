"""Falcon research: exact reference term and accumulation order.

Preserve all ABI/range behavior; no official verifier changes.
The sparse-convolution 47650-gas result remains separate.
"""
import argparse
import hashlib
import json
from pathlib import Path
try:
    from .falcon_sparse_square_screen import screen, TARGET, emit
except ImportError:
    from falcon_sparse_square_screen import screen, TARGET, emit

Q=12289
BOUND=34034726

def rep(x):
    return sum(x<<(32*i) for i in range(8))

def make_source(width,center,range_mode):
    if width not in (4,8,16):raise ValueError("unroll")
    if center not in ("exact","signed"):raise ValueError("center")
    lines=[
       "// SPDX-License-Identifier: MIT",
       "// Copyright (C) 2026 - ZKNOX",
       "// Upstream ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).",
       "// Independent calldata streaming and unroll schedule; reference term/order retained.",
       'object "FalconTermMatched" { code {',
       '  if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) { revert(0,0) }',
       '  if badRange(4) { revert(0,0) }',
       '  if badRange(2052) { revert(0,0) }',
       '  let total := 0',
       '  for { let p := 4 } lt(p,1028) { p := add(p,32) } {',
       '    let s := calldataload(p)',
       '    let h := calldataload(add(p,2048))',
    ]
    if width<16:lines.append(f'    for {{ let j := 0 }} lt(j,{16//width}) {{ j := add(j,1) }} {{')
    for k in range(width):
        lines.append(f'      total := add(total,square(addmod(and(shr({16*k},h),65535),sub(12289,and(shr({16*k},s),65535)),12289)))')
    if width<16:lines.extend((f'      s := shr({16*width},s) h := shr({16*width},h)','    }'))
    lines+=['  }','  let invalidS2 := 0','  for { let p := 1028 } lt(p,2052) { p := add(p,32) } {','    let b := calldataload(p)']
    if range_mode=="packed":
        lines.append('    invalidS2 := or(invalidS2,badWord(b))')
    if width<16:lines.append(f'    for {{ let j := 0 }} lt(j,{16//width}) {{ j := add(j,1) }} {{')
    for k in range(width):
        body=f'let x := and(shr({16*k},b),65535) '
        if range_mode=="scalar":body+='invalidS2 := or(invalidS2,iszero(lt(x,12289))) '
        lines.append('      { '+body+'total := add(total,square(x)) }')
    if width<16:lines.extend((f'      b := shr({16*width},b)','    }'))
    flag=f'and(invalidS2,{rep(65536):#x})' if range_mode=="packed" else 'invalidS2'
    lines+=['  }',f'  mstore(0,and(iszero({flag}),iszero(gt(total,{BOUND}))))','  return(0,32)',
       f'  function badWord(w) -> bad {{ bad := or(add(and(w,{rep(65535):#x}),{rep(65536-Q):#x}),add(and(shr(16,w),{rep(65535):#x}),{rep(65536-Q):#x})) }}',
       f'  function badRange(base) -> bad {{ let accum := 0 for {{ let p := base }} lt(p,add(base,1024)) {{ p := add(p,32) }} {{ accum := or(accum,badWord(calldataload(p))) }} bad := and(accum,{rep(65536):#x}) }}']
    if center=="exact":
        lines.append('  function square(v) -> out { let cond := gt(v,6144) let c := add(mul(cond,sub(12289,v)),mul(sub(1,cond),v)) out := mul(c,c) }')
    else:
        lines.append('  function square(v) -> out { let c := sub(v,mul(gt(v,6144),12289)) out := mul(c,c) }')
    return "\n".join(lines+['} }'])+"\n"

def selfcheck():
    mask=(1<<256)-1
    for x in range(65536):
        c=int(x>6144)
        a=(c*(Q-x)+(1-c)*x)&mask
        b=(x-c*Q)&mask
        assert (a*a)&mask==(b*b)&mask
    for width in (4,8,16):
        assert [j*width+k for j in range(16//width) for k in range(width)]==list(range(16))
    return 65536

def prepare(path):
    from scripts.agent698.outcome_worker import read_frontiers,eligible_frontier
    emit(stage="math",scalar_cases=selfcheck(),official_equivalence=False)
    live,_,active,_=read_frontiers()
    if TARGET not in active or not eligible_frontier(live.get(TARGET),TARGET):raise SystemExit("No fresh eligible frontier")
    variants=[]
    # Exact reference terms first; signed and packed alternatives secondary.
    for width,center,mode in ((8,"exact","scalar"),(16,"exact","scalar"),(4,"exact","scalar"),
                              (8,"exact","packed"),(16,"signed","scalar"),(8,"signed","packed")):
        src=make_source(width,center,mode)
        variants.append({"name":f"term_{width}_{center}_{mode}","source":src,
            "source_sha256":hashlib.sha256(src.encode()).hexdigest(),"compiler":{
                "language":"Yul","optimize":False,"optimize_runs":200,"via_ir":False}})
    path.write_text(json.dumps({"target":TARGET,"frontier":live[TARGET],"variants":variants},sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--self-test",action="store_true");g.add_argument("--prepare",type=Path);g.add_argument("--screen",type=Path)
    a=p.parse_args()
    if a.self_test:emit(scalar_cases=selfcheck())
    elif a.prepare:prepare(a.prepare)
    else:screen(a.screen,prefer_exact=True)
