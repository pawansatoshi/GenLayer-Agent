"""Cyclic correlation of pair vectors. No external libraries."""
from random import Random
rng=Random(3460)
U=2**256-1
L=U//65537
B=2**32
def reverse(v,stop):
    for n in (32,64,128):
        if n>stop: break
        m=U//(2**n+1)
        v=((v&m)<<n)|((v>>n)&m)
    return v
def energy(xs):
    v=sum(x<<(16*i) for i,x in enumerate(xs))
    r=reverse(v,64)
    a=(v&L)*(r&L)%U
    b=(v&(L<<16))*(r&(L<<16))%U
    return a+(b>>32)
assert 32*6144**2 < B
for i in range(20000):
    x=[6144 if i==0 or i==j+1 else 0 if i<=32 else rng.randrange(6145) for j in range(32)]
    assert (energy(x[:16])+energy(x[16:]))//B**3%B==sum(t*t for t in x)
print('20000 cyclic products passed')
