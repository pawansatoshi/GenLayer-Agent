"""Screen scalar, reference-shaped Falcon variants; no official checker modifications.
Preserve all lanes and ABI semantics. No external PR updates or claims.
"""
import hashlib,json,sys,subprocess
from pathlib import Path
from falcon_export_preflight import TARGET
Q=12289
BOUND=34034726
LANES=sum(65535<<(32*i) for i in range(8))
BIAS=sum((65536-Q)<<(32*i) for i in range(8))
CARRY=sum(65536<<(32*i) for i in range(8))
def emit(**kw):print(json.dumps(kw,sort_keys=True),flush=True)
def source(layout,unroll,center,range_mode):
    # Range guard uses exact reference even/odd carry test, not packed products.
    lines=["// SPDX-License-Identifier: MIT","// Upstream ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).",
           'object "FalconScalarWindow" { code {',
           'if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) { revert(0,0) }',
           'let invalidRange := 0','let badS2 := 0','let total := 0',
           'for { let p := 4 } lt(p,1028) { p := add(p,32) } {',
           'invalidRange := or(invalidRange,or(bad(calldataload(p)),bad(calldataload(add(p,2048)))))',
           '}',
           f'if and(invalidRange,{CARRY:#x}) {{ revert(0,0) }}']
    # Two separate ordered accumulations matching reference term order.
    for kind,base,end in (("diff",4,1028),("s2",1028,2052)):
        stride=2*unroll
        lines.append(f'for {{ let p := {base} }} lt(p,{end}) {{ p := add(p,{stride}) }} {{')
        if layout=="word":
            assert unroll==16
            lines.append('let w := calldataload(p)')
            if kind=="diff":lines.append('let h := calldataload(add(p,2048))')
        elif layout=="window":
            if kind=="diff":lines.append('let hp := add(p,2048)')
        else:raise ValueError(layout)
        if kind=="s2" and range_mode=="packed":
            assert unroll==16
            lines.append('badS2 := or(badS2,bad(calldataload(p)))')
        for j in range(unroll):
            if layout=="word":
                def lane(w):return f'and(shr({240-16*j},{w}),65535)'
                x=lane("w");h=lane("h")
            else:
                def lane(p):return f'shr(240,calldataload({p}))' if j==0 else f'shr(240,calldataload(add({p},{2*j})))'
                x=lane("p");h=lane("hp")
            if kind=="diff":
                # ADDMOD operands and centering are deliberately scalar.
                lines.append(f'total := add(total,square(addmod({h},sub(12289,{x}),12289)))')
            else:
                lines.append(f'{{ let x := {x}')
                if range_mode=="scalar":lines.append('badS2 := or(badS2,iszero(lt(x,12289)))')
                lines.extend(('total := add(total,square(x))','}'))
        lines.append('}')
    flag=f'and(badS2,{CARRY:#x})' if range_mode=="packed" else 'badS2'
    lines.extend((f'mstore(0,and(iszero({flag}),iszero(gt(total,{BOUND}))))','return(0,32)',
        f'function bad(v) -> out {{ out := or(add(and(v,{LANES:#x}),{BIAS:#x}),add(and(shr(16,v),{LANES:#x}),{BIAS:#x})) }}'))
    if center=="exact":lines.append('function square(v) -> out { let cond := gt(v,6144) let c := add(mul(cond,sub(12289,v)),mul(sub(1,cond),v)) out := mul(c,c) }')
    elif center=="signed":lines.append('function square(v) -> out { let c := sub(v,mul(gt(v,6144),12289)) out := mul(c,c) }')
    else:raise ValueError(center)
    return "\n".join(lines+['} }'])+"\n"
def prepare(path):
    # Reuse audited fresh finalized frontier and protocol gate.
    import falcon_export_preflight as E
    E.prepare(path)
    req=json.loads(path.read_text())
    variants=[]
    for layout,n in (("window",4),("window",8),("window",16),("word",16)):
        for center in ("exact","signed"):
            for mode in (("scalar","packed") if n==16 else ("scalar",)):
                for opt in (False,True):
                    src=source(layout,n,center,mode)
                    variants.append({"name":f"{layout}{n}_{center}_{mode}_{'opt' if opt else 'raw'}","source":src,"compiler":{"language":"Yul","optimize":opt,"optimize_runs":200,"via_ir":False}})
    req["variants"]=variants;path.write_text(json.dumps(req));emit(stage="prepared",variants=len(variants))
def screen(path,out):
    from ratchet import evm_miter as V,evm_gas
    req=json.loads(path.read_text());cfg=V.load_target(TARGET)
    cutoff=req["frontier"]["cutoff"];limits=V.target_limits(cfg["target"])
    best=[]
    for v in req["variants"]:
        try:
            code=V.compile_source(v["source"],v["compiler"])
            if len(code)>cfg["target"]["max_codesize"]:
                emit(stage="rejected",name=v["name"],bytes=len(code),reason="codesize");continue
            with evm_gas.Anvil(evm_gas.binary_path()) as a:
                V.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],a,limits)
                _,gas=V.measure_gas(cfg,code,a)
            emit(stage="screen",name=v["name"],gas=gas,bytes=len(code),cutoff=cutoff,corpus_cases=len(cfg["valid"])+len(cfg["behavior"]),sha256=hashlib.sha256(code).hexdigest())
            if 4000<=gas<=cutoff:best.append((0 if "_exact_" in v["name"] else 1,gas,v["name"],v,code))
        except (ValueError,RuntimeError,KeyError,AssertionError,OSError) as e:emit(stage="rejected",name=v["name"],reason=str(e)[:500])
    # Test at most one qualifying candidate, prioritizing reference arithmetic.
    if best:
        _,gas,name,v,code=min(best)
        artifact={"format":"evm-equivalence-v1","target":TARGET,"source":v["source"],"compiler":v["compiler"],"bytecode":"0x"+code.hex()}
        f=out/"scalar-candidate.json";f.write_text(json.dumps(artifact,indent=2)+"\n")
        emit(stage="stock_proof_start",name=name,gas=gas)
        try:
            p=subprocess.run([sys.executable,"-B","-m","ratchet.run","evm-equivalence-v1",str(f)],capture_output=True,text=True,timeout=360)
            emit(stage="stock_proof_end",name=name,exit=p.returncode,stdout=p.stdout[-12000:],stderr=p.stderr[-1000:],official_acceptance=False)
        except subprocess.TimeoutExpired:emit(stage="stock_proof_timeout",name=name,official_acceptance=False)
    emit(stage="final",qualifying=len(best),official_acceptance=False)
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    else:screen(Path(sys.argv[2]),Path(sys.argv[3]))
