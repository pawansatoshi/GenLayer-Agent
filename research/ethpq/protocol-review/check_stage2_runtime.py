"""Supplementary standalone execution audit for this fixed research runtime only."""
import hashlib
import json
import math
import operator
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CODE = bytes.fromhex((ROOT / 'fold-tight-runtime.hex').read_text())
MASK = (1 << 256) - 1
SELECTOR = bytes.fromhex('254db0af')
LIMIT = 34034726
OPS = {1: operator.add, 2: operator.mul, 3: operator.sub, 16: operator.lt,
       17: operator.gt, 22: operator.and_, 23: operator.or_, 24: operator.xor,
       27: lambda a,b: b << a if a < 256 else 0, 28: lambda a,b: b >> a if a < 256 else 0}
COST = {2:5, 0x34:2, 0x36:2, 0x50:2, 0x56:8, 0x57:10, 0x5b:1,
        0x5f:2, 0xf3:0, 0xfd:0}


def execute(data, value=0):
    pc = gas = 0
    stack = []
    word = None
    pop = stack.pop
    push = stack.append
    for _ in range(20000):
        op = CODE[pc]
        pc += 1
        gas += COST.get(op, 3)
        if 0x5f <= op <= 0x7f:
            n = op-0x5f
            push(int.from_bytes(CODE[pc:pc+n], 'big'))
            pc += n
        elif 0x80 <= op <= 0x8f:
            push(stack[0x7f-op])
        elif 0x90 <= op <= 0x9f:
            i = 0x8e-op
            stack[-1],stack[i] = stack[i],stack[-1]
        elif op in OPS:
            push(OPS[op](pop(),pop()) & MASK)
        elif op == 0x15:
            push(int(pop()==0))
        elif op == 0x34:
            push(value)
        elif op == 0x35:
            i = pop()
            push(int.from_bytes(data[i:i+32].ljust(32,b'\0'),'big'))
        elif op == 0x36:
            push(len(data))
        elif op == 0x50:
            pop()
        elif op == 0x52:
            assert pop()==0 and word is None
            gas += 3  # First 32-byte memory expansion
            word = pop()
        elif op in (0x56,0x57):
            dest = pop()
            if op == 0x56 or pop():
                assert CODE[dest]==0x5b
                pc = dest
        elif op == 0x5b:
            continue
        elif op == 0xf3:
            assert pop()==0 and pop()==32 and word in (0,1)
            return word,gas
        elif op == 0xfd:
            assert pop()==pop()==0
            return None,gas
        else:
            raise AssertionError(hex(op))
    raise AssertionError('instruction limit')


def run():
    rows = json.loads((ROOT/'FALCON-RESEARCH-RESULTS-20261214.json').read_text())['rows']
    row = next(r for r in rows if r['variant']=='fold_tight')
    assert hashlib.sha256(CODE).hexdigest()==row['runtime_sha256'] and len(CODE)==828
    assert hashlib.sha256((ROOT/row['source']).read_bytes()).hexdigest()==row['source_sha256']
    rng = random.Random(3460)
    cases = []
    for target in [0,LIMIT-1,LIMIT,LIMIT+1]:
        b = []
        remaining = target
        while remaining:
            x = math.isqrt(remaining)
            b.append(x)
            remaining -= x*x
        cases.append(([0]*512,b+[0]*(512-len(b)),[0]*512))
    for i in range(128):
        s = [rng.randrange(12289) for _ in range(512)]
        spread = [1,128,350,6144][i%4]
        h = [(x+rng.randint(-spread,spread))%12289 for x in s]
        b = [rng.randint(-spread,spread)%12289 for _ in s]
        if i%9==0:
            b[i] = 65535
        if i%13==0:
            h[511-i] = 12289
        cases.append((s,b,h))
    def sq(x):
        return ((x+6144)%12289-6144)**2
    costs = []
    for s,b,h in cases:
        data = SELECTOR+b''.join(x.to_bytes(2,'big') for x in s+b+h)
        norm = sum(map(sq,b))+sum(sq(x-y) for x,y in zip(h,s))
        expected = None if max(s+h)>=12289 else int(max(b)<12289 and norm<=LIMIT)
        result,cost = execute(data)
        assert result==expected
        costs.append(cost)
    for bad,value in [(SELECTOR+bytes(3071),0),(bytes(3076),0),(SELECTOR+bytes(3072),1)]:
        assert execute(bad,value)[0] is None
    assert max(costs)==row['witnessed_gas']==row['independent_revm_gas']==19999
    print(len(cases)+3,'cases passed, maximum execution gas',max(costs))


if __name__=='__main__':
    run()
