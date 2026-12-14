"""Exact base-2^32 dot test with a shared reversal of adjacent pairs."""
from random import Random
rng=Random(3460)
M=(1<<256)-1
L=M//65537
assert 32*6144**2 < 1<<32
def dot(xs):
    v=sum(x<<(16*i) for i,x in enumerate(xs))
    r=v
    for n in (32,64,128):
        m=M//((1<<n)+1)
        r=((r&m)<<n)|((r>>n)&m)
    return (v&L)*(r&L)+((v>>16)&L)*((r>>16)&L)
for i in range(20000):
    xs=[6144 if i==0 or i==j+1 else 0 if i<=32 else rng.randrange(6145) for j in range(32)]
    assert ((dot(xs[:16])+dot(xs[16:]))&M)>>224==sum(x*x for x in xs)
print('20000 dual products passed')
