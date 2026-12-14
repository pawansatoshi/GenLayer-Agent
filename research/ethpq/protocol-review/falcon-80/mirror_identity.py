"""Exact recovery of the central coefficient of a dense palindromic product."""
from random import Random
B=65536
T=B**16
M=B**2-1
H=6144

def pack(a):
    return sum(x<<(16*i) for i,x in enumerate(a))

def product(a):
    return pack(a)*pack(a[::-1])

def recover(z):
    upper,lower=divmod(z,T)
    digit,left=divmod(lower,B**15)
    tag=(upper-left)%M
    carry_in,carry_out=divmod(tag,B)
    return digit+B*carry_out-carry_in

def check():
    assert 64*H**2 < M
    incoming=60*H**2//(B-1)
    outgoing=(64*H**2+incoming)//B
    assert incoming*B+outgoing<M
    assert 4*H**2*(T-1)**2//(B-1)**2 < T*T//16
    rng=Random(17300)
    for t in range(20000):
        parts=[[([0,1,256,6144,258,513][t] if t<6 else rng.randrange(H+1)) for i in range(16)] for j in range(4)]
        z=sum(map(product,parts))
        assert recover(z)==sum(x*x for p in parts for x in p)
        # Independent emulation of a wide multiply-and-accumulate.
        hi=lo=0
        for p in parts:
            l=product(p)%T
            r=product(p)%(T-1)
            hi+=((r-l-int(r<l))%T)+int(lo+l>=T)
            lo=(lo+l)%T
        assert z==hi*T+lo
    print('20000 dense groups passed. Carry bounds',incoming,outgoing)

if __name__=='__main__':check()
