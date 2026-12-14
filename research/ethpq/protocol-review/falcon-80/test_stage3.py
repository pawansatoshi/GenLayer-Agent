"""Check one generated straight-line block on independent symbolic frame positions."""
from stage3 import make, U
from random import Random
import operator
binary={1:operator.add,2:operator.mul,3:operator.sub,22:operator.and_,23:operator.or_,24:operator.xor,27:lambda a,b:b<<a,28:lambda a,b:b>>a}
def execute(code,frame,words):
    s=frame[::-1]
    pc=0
    while pc<len(code):
        op=code[pc]
        pc+=1
        if op in binary:s.append(binary[op](s.pop(),s.pop())&U)
        elif op==9:
            a,b,m=s.pop(),s.pop(),s.pop()
            assert m==U
            s.append(a*b%m)
        elif op==53:s.append(words[s.pop()])
        elif 96<=op<128:
            n=op-95
            s.append(int.from_bytes(code[pc:pc+n],'big'))
            pc+=n
        elif 128<=op<144:s.append(s[127-op])
        elif 144<=op<160:
            i=142-op
            s[i],s[-1]=s[-1],s[i]
        else:raise AssertionError(op)
    return s[::-1]

def test(cyclic):
    cs,code=make(cyclic)
    rng=Random(3460)
    def pack(x):return sum(a<<(16*i) for i,a in enumerate(x))
    def sq(x):return ((x+6144)%12289-6144)**2
    for n in range(1024):
        inv=bad=total=0
        for p in range(4,1028,32):
            s,b,h=([rng.randrange(12289) for _ in range(16)] for _ in range(3))
            if n==0:s,b,h=[0]*16,[6144]*16,[6144]*16
            if n==1:s,b,h=[12288]*16,[0]*16,[0]*16
            if n%3==2 and p==996:b[n%16]=65535
            if n%7==3 and p==996:h[n%16]=12289
            f=execute(code,[total,p,inv,bad]+cs,{p:pack(s),p+1024:pack(b),p+2048:pack(h)})
            f=f[1:4]+f[:1]+f[4:]
            assert f[0]==p+32 and f[4:]==cs,(p,f,cs)
            high=U//65535*32768
            assert bool(f[1]&high)==(max(s+h)>=12289)
            assert bool(f[2]&high)==(max(b)>=12289)
            if max(s+h+b)<12289:assert f[3]==total+sum(map(sq,b))+sum(sq(x-y) for x,y in zip(h,s))
            inv,bad,total=f[1:4]
    print('32768 blocks passed')
if __name__=='__main__':
    test(False)
    test(True)
