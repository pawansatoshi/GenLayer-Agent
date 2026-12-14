"""Independent exact integer models. Run python3 energy-check.py."""
from random import Random
Q,H=12289,6144
U=(1<<256)-1
G=((0,2),(0,2,6),(0,4,6))
def pack(v): return sum(x<<(16*i) for i,x in enumerate(v))
def rep(v): return pack([v]*16)
def shifted(v): return v+rep(H)-(((v+rep(32767-H))&rep(32768))>>15)*Q
def center(x): return (x+H)%Q-H
def test():
    # Four squares of sparse polynomials, at most three ordered pairs
    # in each coefficient per square. No carry in any base-2^32 digit.
    assert 12*(2*H)**2 < 2**32
    assert 1024*(2*H)**2 < 2**64
    assert 1024*2*H < 2**32
    for t in range(1-Q,Q):
        d=t+Q-Q*(t>=0)
        assert shifted(rep(d))==rep(center(t)+H)
    rng=Random(3460)
    m=sum(65535<<i for i in range(0,256,32))
    for trial in range(512):
        col=lin=direct=mag=0
        for _ in range(32):
            v,w=([([0,H,H+1,Q-1][trial] if trial<4 else rng.randrange(Q)) for _ in range(16)] for j in range(2))
            direct+=sum(center(x)**2 for x in v+w)
            a,b=shifted(pack(v)),shifted(pack(w))
            z=a+b
            lin+=(z&m)+((z>>16)&m)
            for k,g in enumerate(G):
                mask=sum(16383<<(16*i) for i in g)
                proj=sum(0xffffffff<<(32*i) for i in g)
                for idx,pair in enumerate(((a,b),(pack([abs(center(x)) for x in v]),pack([abs(center(x)) for x in w])))):
                    e=sum(((x>>(64*k+j))&mask)**2 for x in pair for j in (0,16))&U&proj
                    if idx: mag+=e
                    else: col+=e
        fold=lambda x,n: ((x*sum(1<<i for i in range(0,256,n)))&U)>>(256-n)
        assert fold(mag,64)==direct==fold(col,64)+1024*H**2-2*H*fold(lin,32)
    print('24577 differences and 512 full norms passed')
if __name__=='__main__': test()
