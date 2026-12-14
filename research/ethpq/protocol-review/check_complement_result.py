"""Check both archived runtimes and a conditional stack-accounting bound."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json
import sys
from check_stage4_boundaries import verify
import audit_stage3 as evm

root=Path(__file__).resolve().parent
ledger=json.loads((root/'FALCON-RESEARCH-RESULTS-20261214.json').read_text())

def subtotal():
    # Count operations in disjoint parts of the restricted template.
    # Gas minus twice the net stack increase of each instruction.
    energy = 256*(12+5)+255*5
    guards = 96*(3+5)+190*5
    fold = 64*(5+5+7+5+5)
    reduce = 32*(5+5+5+7+5+5)
    assert (energy,guards,fold,reduce)==(5627,1718,1728,1024)
    return energy+guards+fold+reduce

def trace():
    counts=Counter()
    def observe(frame,event,arg):
        if frame.f_code is evm.execute.__code__ and event=='line':
            if frame.f_lineno==opcode_line:
                ops.append(frame.f_locals['op'])
        return observe
    import inspect
    lines,start=inspect.getsourcelines(evm.execute)
    opcode_line=start+next(i for i,s in enumerate(lines) if s.strip()=='pc += 1')
    ops=[]
    old=sys.gettrace()
    try:
        sys.settrace(observe)
        result,gas=evm.execute(evm.SELECTOR+bytes(3072))
    finally:
        sys.settrace(old)
    assert result==1
    counts.update(ops)
    assert counts[0x35]>=96 and counts[9]>=256 and counts[0x16]>=352
    assert counts[0x17]>=190 and counts[0x18]>=64
    assert counts[0x1c]>=96 and counts[2]>=96
    assert counts[1]+counts[3]>=255+96+64+32*3
    def delta(op):
        if op in (0x34,0x36,0x58) or 0x5f<=op<=0x8f:return 1
        if 0x90<=op<=0x9f or op in (0x15,0x35,0x5b):return 0
        if op in (0x52,0x57,0xf3,0xfd,8,9):return -2
        assert op in evm.OPS or op in (6,0x50,0x56),hex(op)
        return -1
    weights={op:evm.COST.get(op,3)-2*delta(op) for op in counts}
    assert min(weights.values())>=0
    height=sum(delta(op) for op in ops)
    assert height>=0 and sum(weights[op] for op in ops)+2*height+3==gas
    print('Stack check',len(ops),'instructions, final height',height,'gas',gas)

if __name__=='__main__':
    print('Restricted subtotal',subtotal())
    assert subtotal()==10097
    for name in ('compact_frame','complement_pair'):
        code=bytes.fromhex((root/(name+'-runtime.hex')).read_text())
        row=next(x for x in ledger['rows'] if x['variant']==name)
        assert sha256(code).hexdigest()==row['runtime_sha256']
        assert sha256((root/row['source']).read_bytes()).hexdigest()==row['source_sha256']
        assert len(code)==row['bytes']<=989
        assert evm.check(code)==row['witnessed_gas']==row['independent_revm_gas']
        trace()
        verify(code)
