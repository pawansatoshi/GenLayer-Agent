"""Independent check of generated blocks and recorded candidate runtimes."""
import hashlib
import json
import math
import operator
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
from stage3 import closed, assemble, U, R
CODE = b''
MASK = (1 << 256) - 1
SELECTOR = bytes.fromhex('254db0af')
LIMIT = 34034726
OPS = {1: operator.add, 2: operator.mul, 3: operator.sub, 16: operator.lt,
       17: operator.gt, 22: operator.and_, 23: operator.or_, 24: operator.xor,
       27: lambda a,b: b << a if a < 256 else 0, 28: lambda a,b: b >> a if a < 256 else 0}
COST = {6:5, 8:8, 9:8,0x58:2,2:5, 0x34:2, 0x36:2, 0x50:2, 0x56:8, 0x57:10, 0x5b:1,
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
        elif op==6:
            a,b=pop(),pop()
            push(a%b if b else 0)
        elif op==8:
            a,b,m=pop(),pop(),pop()
            assert m==MASK
            push((a+b)%m)
        elif op==9:
            a,b,m=pop(),pop(),pop()
            assert m==MASK
            push(a*b%m)
        elif op==0x58:
            push(pc-1)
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



def model(negative=False):
    # Synthetic return for testing just the generated expression. No ABI assumed.
    # top = bad, invalid, total. Verify output order without relying on solc.
    m=32768*R
    return closed(negative)+bytes.fromhex(assemble(f'{m} mask zero s1 {m} mask zero mask s1 {LIMIT} s1 gt zero mask 0'))+bytes.fromhex('5260205ff3')

def cases():
    for target in (0,1,LIMIT-1,LIMIT,LIMIT+1,1024*6144**2):
        xs=[]
        while target:
            a=min(math.isqrt(target),6144)
            xs.append(a)
            target-=a*a
        xs += [0]*(1024-len(xs))
        yield [0]*512,xs[:512],xs[512:]
    rng=random.Random(17300)
    for i in range(256):
        s=[rng.randrange(12289) for _ in range(512)]
        spread=(1,128,311,315,320,6144)[i%6]
        b=[rng.randint(-spread,spread)%12289 for _ in s]
        h=[(x+rng.randint(-spread,spread))%12289 for x in s]
        if i%11==0:b[i]=12289
        if i%13==0:h[511-i]=65535
        yield s,b,h

def check(code,source_only=False):
    global CODE
    CODE=code
    def sq(x):return ((x+6144)%12289-6144)**2
    costs=[]
    for s,b,h in cases():
        data=SELECTOR+b''.join(x.to_bytes(2,'big') for x in s+b+h)
        norm=sum(map(sq,b))+sum(sq(x-y) for x,y in zip(h,s))
        expected=(0 if source_only else None) if max(s+h)>=12289 else int(max(b)<12289 and norm<=LIMIT)
        result,cost=execute(data)
        assert result==expected,(result,expected,norm)
        costs.append(cost)
    if not source_only:
        for data,value in [(bytes(3076),0),(SELECTOR+bytes(3071),0),(SELECTOR+bytes(3072),1)]:
            assert execute(data,value)[0] is None
    print(len(costs),'norm cases, maximum gas',max(costs),'source-only model' if source_only else 'compiled runtime')
    return max(costs)

if __name__=='__main__': check(model(),True);check(model(True),True)
