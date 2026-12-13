"""MIT-licensed research-only LeanPCS sumcheck paired residue experiment.

Reuses Agent 698's radix16 sparse-correction Karatsuba construction.
Shared alpha residues are prepared once for both Horner products; each
scalar product computes two 64x64 carryless products in disjoint lanes.
No submission, signing, network, or checker modification.
"""
import hashlib
import json
import random
import sys
from pathlib import Path

M = (1 << 64) - 1
M128 = (1 << 128) - 1
W = (1 << 256) - 1
R = 0x1111111111111111
P = R | (R << 128)
PAR = sum(1 << i for i in range(0, 256, 4))
TARGET = "leanpcs-privacy-piop-sumcheck-evm"
RAW_HASH = "382f4b89f6f4f87125f0b2d5bdc6f04b3f92c23b5bf41c048f4baf9b6d5e3020"
DESCRIPTOR = "6fc040e9e322c592f4e71d55a16f92686e53928457d206bc8d471e603a4d87cd"

def cl(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a <<= 1
        b >>= 1
    return r

def red(p):
    for i in range(127, 63, -1):
        if (p >> i) & 1:
            p ^= ((1 << 64) | 27) << (i - 64)
    return p

def prep(a):
    B = (a & M) | ((a >> 64) << 128)
    return [(B >> i) & P for i in range(4)]

def pair(a, b, c, d):
    x, y, z = (a*c)&PAR, (b*d)&PAR, ((a^b)*(c^d))&PAR
    return x ^ ((x^y^z)<<1) ^ (y<<2)

def kernel(a, v):
    u = [(a >> i) & (R ^ 1) for i in range(4)]
    x = pair(u[0], u[1], v[0], v[1])
    y = pair(u[2], u[3], v[2], v[3])
    z = pair(u[0]^u[2], u[1]^u[3], v[0]^v[2], v[1]^v[3])
    r = x ^ ((x^y^z)<<2) ^ (y<<4)
    for i in range(4):
        r ^= (a&15)*(v[i]<<i)
    return r&W

def field(v, b):
    x, y = kernel(b&M, v), kernel(b>>64, v)
    p0, p1, mid = x&M128, y>>128, (x>>128)^(y&M128)
    return red(p0^p1) | (red(mid^(p1<<1))<<64)

def oracle(a, b):
    x,y,u,v = a&M,a>>64,b&M,b>>64
    p = cl(y,v)
    return red(cl(x,u)^p) | (red(cl(x,v)^cl(y,u)^(p<<1))<<64)

def check_model():
    for i in range(128):
        v = prep(1<<i)
        for j in range(128):
            assert field(v,1<<j)==oracle(1<<i,1<<j)
    rng = random.Random(698)
    for _ in range(4096):
        a,b,c = (rng.getrandbits(128) for _ in range(3))
        v=prep(a)
        assert field(v,b)==oracle(a,b)
        assert field(v,c^field(v,b))==oracle(a,c^oracle(a,b))
    edges = [0,1,M128,M,M<<64]
    for a in edges:
        for b in edges:
            assert field(prep(a),b)==oracle(a,b)
    # Carry-isolation: 15 occupied radix-16 digits on the left, and
    # disjoint packed right lanes. Each coefficient is <= 15.
    assert (R^1).bit_count()==15
    assert P.bit_count()==32
    assert 15<16
    return {"basis":16384,"random_rounds":4096,"edge":25,
            "coefficient_bound":15,"scope":"independent integer model"}

def source(memory):
    vdecl = "" if memory else ", v0, v1, v2, v3"
    vload = "\n".join(f"let v{i} := mload({0x200+32*i:#x})" for i in range(4)) if memory else ""
    vp = "" if memory else ", v0, v1, v2, v3"
    prep_lines = "\n".join(
        f"mstore({0x200+32*i:#x}, and(shr({i}, B), {P:#x}))" if memory
        else f"let v{i} := and(shr({i}, B), {P:#x})"
        for i in range(4))
    u = "\n".join(f"let u{i} := and(shr({i},a),{R^1:#x})" for i in range(4))
    corrections = [f"mul(low,shl({i},v{i}))" for i in range(4)]
    corr = f"xor(xor({corrections[0]},{corrections[1]}),xor({corrections[2]},{corrections[3]}))"
    return f"""// SPDX-License-Identifier: MIT
// Upstream reference: leanEthereum/leanPCS@38432076ad4b8154f427f4e0eb851e8f799d8dc3.
// Prior art: Agent 698 radix16 sparse residue Karatsuba (pq-ratchets PR 522);
// accepted sumcheck PR 152 shared challenge preprocessing and transcript layout.
// Experimental composition: two-lane common-alpha residue preparation reused across both products.
object "LeanPcsResearch" {{
 code {{
  function rp(a,b,c,d) -> out {{
   let x := and(mul(a,c),{PAR:#x})
   let y := and(mul(b,d),{PAR:#x})
   let z := and(mul(xor(a,b),xor(c,d)),{PAR:#x})
   out := xor(x,xor(shl(1,xor(x,xor(y,z))),shl(2,y)))
  }}
  function pcl(a{vdecl}) -> out {{
   {vload}
   {u}
   let low := and(a,15)
   out := {corr}
   let x := rp(u0,u1,v0,v1)
   let y := rp(u2,u3,v2,v3)
   let z := rp(xor(u0,u2),xor(u1,u3),xor(v0,v2),xor(v1,v3))
   out := xor(out,xor(x,xor(shl(2,xor(x,xor(y,z))),shl(4,y))))
  }}
  function reduce(p) -> out {{
   let hi := shr(64,p)
   let v := xor(hi,xor(shr(63,hi),xor(shr(61,hi),shr(60,hi))))
   out := and(xor(p,xor(v,xor(shl(1,v),xor(shl(3,v),shl(4,v))))),{M:#x})
  }}
  function field(b{vdecl}) -> out {{
   let x := pcl(and(b,{M:#x}){vp})
   let y := pcl(shr(64,b){vp})
   let p1 := shr(128,y)
   let mid := xor(shr(128,x),and(y,{M128:#x}))
   out := or(reduce(xor(and(x,{M128:#x}),p1)),shl(64,reduce(xor(mid,shl(1,p1)))))
  }}
  if or(lt(calldatasize(),740),xor(shr(224,calldataload(0)),0x791cd9d1)) {{ revert(0,0) }}
  if callvalue() {{ revert(0,0) }}
  let bad := or(calldataload(100),calldataload(708))
  for {{ let off := 132 }} lt(off,708) {{ off := add(off,32) }} {{
   bad := or(bad,calldataload(off))
  }}
  if shr(128,bad) {{ revert(0,0) }}
  calldatacopy(0,4,128)
  mstore(0x100,mload(64))
  mstore(0,keccak256(0,128))
  let running := calldataload(100)
  let ok := 1
  for {{ let r := 0 }} lt(r,6) {{ r := add(r,1) }} {{
   calldatacopy(32,add(132,mul(96,r)),96)
   ok := and(ok,eq(xor(mload(64),mload(96)),running))
   let state := keccak256(0,128)
   mstore(0,state)
   let alpha := and(state,{M128:#x})
   mstore(add(0x120,shl(4,r)),shl(128,alpha))
   let B := or(and(alpha,{M:#x}),shl(128,shr(64,alpha)))
   {prep_lines}
   running := xor(mload(32),field(xor(mload(64),field(mload(96){vp})){vp}))
  }}
  let finalEval := calldataload(708)
  ok := and(ok,eq(running,finalEval))
  mstore(0x180,finalEval)
  mstore(0,keccak256(0x100,160))
  mstore(32,ok)
  return(0,64)
 }}
}}
"""


def schedule_source(memory, variant):
    src=source(memory)
    if variant=="baseline":
        return src
    # Remove repeated dynamic function-call overhead, preserving the exact
    # same polynomial operations. Scoped locals reduce stack live ranges.
    calls=[
        ("x","u0","u1","v0","v1"),
        ("y","u2","u3","v2","v3"),
        ("z","xor(u0,u2)","xor(u1,u3)","xor(v0,v2)","xor(v1,v3)"),
    ]
    for name,a,b,c,d in calls:
        old=f"let {name} := rp({a},{b},{c},{d})"
        new=f"""let {name}
   {{
    let p := and(mul({a},{c}),{PAR:#x})
    let q := and(mul({b},{d}),{PAR:#x})
    let t := and(mul(xor({a},{b}),xor({c},{d})),{PAR:#x})
    {name} := xor(p,xor(shl(1,xor(p,xor(q,t))),shl(2,q)))
   }}"""
        assert src.count(old)==1
        src=src.replace(old,new)
    if variant in ("inline-guard","inline-guard-parallel"):
        old="""for { let off := 132 } lt(off,708) { off := add(off,32) } {
   bad := or(bad,calldataload(off))
  }"""
        new="\n  ".join(f"bad := or(bad,calldataload({off}))" for off in range(132,708,32))
        assert src.count(old)==1
        src=src.replace(old,new)
    if variant=="inline-guard-parallel":
        # Both independent 128-bit polynomial lanes are reduced together.
        # The high halves occupy offsets 0 and 128 after shifting; masks
        # prevent shifts from transferring bits across the lane boundary.
        old=f"out := or(reduce(xor(and(x,{M128:#x}),p1)),shl(64,reduce(xor(mid,shl(1,p1)))))"
        lane_mask=M|(M<<128)
        new=f"""let raw := or(xor(and(x,{M128:#x}),p1),shl(128,xor(mid,shl(1,p1))))
   let hi := and(shr(64,raw),{lane_mask:#x})
   let v := xor(hi,xor(and(shr(63,hi),{(1|(1<<128)):#x}),xor(and(shr(61,hi),{(7|(7<<128)):#x}),and(shr(60,hi),{(15|(15<<128)):#x}))))
   let r := and(xor(raw,xor(v,xor(shl(1,v),xor(shl(3,v),shl(4,v))))),{lane_mask:#x})
   out := or(and(r,{M:#x}),shr(64,and(r,{(M<<128):#x})))"""
        assert src.count(old)==1
        src=src.replace(old,new)
    return src


def emit(**row):
    print(json.dumps(row,sort_keys=True),flush=True)

def screen(output, frontier):
    sys.path.insert(0,"/trusted")
    from ratchet import evm_miter as V,evm_gas
    cfg=V.load_target(TARGET)
    f=json.loads(frontier.read_text())
    assert V.reference_hash(cfg)==DESCRIPTOR==f["ledger_record"]["reference_hash"]
    assert hashlib.sha256(cfg["reference"]).hexdigest()==RAW_HASH
    assert cfg["target"]["max_codesize"]==2048
    assert f["scope"]=="latest-final"
    emit(stage="model",**check_model())
    best=None
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        for memory in (True,False):
            for variant in ("baseline","inline","inline-guard","inline-guard-parallel"):
                name=f'{"memory" if memory else "arguments"}-{variant}-plain'
                src=schedule_source(memory,variant)
                compiler={"language":"Yul","optimize":False,"optimize_runs":200,"via_ir":False}
                try:
                    code=V.compile_source(src,compiler)
                    assert code==V.compile_source(src,compiler)
                    size=len(code)
                    if size>2048:
                        emit(stage="screen",variant=name,runtime_bytes=size,status="oversize")
                        continue
                    V.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],anvil,V.target_limits(cfg["target"]))
                    rg,cg=V.measure_gas(cfg,code,anvil)
                    art={"format":"evm-equivalence-v1","target":TARGET,"source":src,"compiler":compiler,"bytecode":"0x"+code.hex()}
                    (output/(name+".json")).write_text(json.dumps(art,indent=2)+"\n")
                    emit(stage="screen",variant=name,status="corpus_pass",corpus_gas=cg,reference_corpus_gas=rg,runtime_bytes=size,corpus_cases=len(cfg["valid"])+len(cfg["behavior"]),sha256=hashlib.sha256(code).hexdigest(),source_rebuild=True,official_equivalence=False)
                    if best is None or cg<best[0]:
                        best=(cg,name,art)
                except Exception as e:
                    emit(stage="screen",variant=name,status="failed",error=(type(e).__name__+": "+str(e))[:1200])
    if best is None:
        raise SystemExit("No screened candidate")
    gas,name,art=best
    (output/"best.json").write_text(json.dumps(art,indent=2)+"\n")
    emit(stage="best",variant=name,corpus_gas=gas,cutoff=f["cutoff"],eligible_for_proof=3500<=gas<=f["cutoff"],submission_ready=False)
    if not 3500<=gas<=f["cutoff"]:
        raise SystemExit("Best candidate outside cutoff; no full proof attempted")

if __name__=="__main__":
    if sys.argv[1]=="model":
        emit(**check_model())
    elif sys.argv[1]=="screen":
        screen(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        raise SystemExit("Unknown mode")
