"""Exhaustive offset reflection and packed no-borrow checks."""
from random import Random
Q=12289
R=(2**256-1)//65535
def pack(xs): return sum(x<<(16*i) for i,x in enumerate(xs))
def mag(x): return min(x%Q,(-x)%Q)
def check(k):
    a=2**k-6145
    def fold(v):return (v^((((v>>k)&R))*((2<<k)-1)))-a*R
    def diff(h,s):
        z=h+(Q+a)*R-s
        return fold(z-((((z+(32768-Q-a)*R)>>15)&R)*Q))
    for t in range(1-Q,Q):
        assert diff(max(0,t)*R,max(0,-t)*R)==mag(t)*R
    for x in range(Q):
        assert fold((x+a)*R)==mag(x)*R
    rng=Random(k)
    for _ in range(10000):
        h,s=([rng.randrange(Q) for _ in range(16)] for j in range(2))
        assert diff(pack(h),pack(s))==pack([mag(x-y) for x,y in zip(h,s)])
        assert fold(pack(h)+a*R)==pack([mag(x) for x in h])
for k in (13,14,15):check(k)
print('3 x (24577 differences, 12289 residues, 10000 mixed pairs) passed')
