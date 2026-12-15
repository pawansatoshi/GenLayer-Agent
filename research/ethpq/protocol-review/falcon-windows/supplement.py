"""Run historical supplemental vectors on a disposable Anvil via eth_call."""
from pathlib import Path
import json
import sys
from types import SimpleNamespace
from ratchet import evm_gas as E

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
import check_stage4_boundaries as boundary
import audit_stage3 as vectors

artifact = json.loads((here/'pass1.json').read_text())
calls = 0
with E.Anvil(E.binary_path()) as anvil:
    sender = E.SENDER

    def execute(data, value=0):
        global calls
        calls += 1
        tx = dict(to=E.TARGET, data='0x'+data.hex(), value=hex(value))
        tx['from'] = sender
        try:
            result = anvil.rpc('eth_call', [tx, 'latest', {E.TARGET: {'code': artifact['bytecode']}, sender: {'balance':'0x100'}}])
        except Exception as exc:
            if 'execution reverted' not in str(exc).lower():
                raise
            return (None,)
        assert len(result)==66 and int(result,16) in (0,1)
        return (int(result,16),)

    for s,b,h in vectors.cases():
        data = vectors.SELECTOR + b''.join(x.to_bytes(2,'big') for x in s+b+h)
        norm = sum(((x+6144)%12289-6144)**2 for x in b+[x-y for x,y in zip(h,s)])
        expected = None if max(s+h)>=12289 else int(max(b)<12289 and norm<=vectors.LIMIT)
        assert execute(data)[0] == expected
    assert calls==262
    for data,value in [(bytes(3076),0),(vectors.SELECTOR+bytes(3071),0),(vectors.SELECTOR+bytes(3072),1)]:
        assert execute(data,value)[0] is None
    # Supply an engine adapter only to this supplemental vector generator.
    boundary.vm = SimpleNamespace(execute=execute, SELECTOR=vectors.SELECTOR, LIMIT=vectors.LIMIT)
    boundary.verify(bytes.fromhex(artifact['bytecode'][2:]))
    assert calls==1033
    print(calls,'Anvil supplemental cases passed')
