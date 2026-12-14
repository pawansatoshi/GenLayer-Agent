"""Independent integer checks of the packed input stage and decision ordering."""
from random import Random

U = 2**256-1
Q = 12289
H = 6144
ONES = U//65535
HIGH = 32768*ONES
BIAS = 20479*ONES
LIMIT = 34034726


def pack(xs):
    return sum(x << (16*i) for i, x in enumerate(xs))


def bad(v):
    return (v | ((v+BIAS) & U)) & HIGH


def magnitude(v):
    mask = (((v+26623*ONES) & HIGH) >> 15)*32767
    return ((v ^ mask)-(mask & (20478*ONES))) & U


def pair(h, s, b):
    v = (h+Q*ONES-s) & U
    d = (v-(((v+BIAS) & HIGH) >> 15)*Q) & U
    return bad(h) | bad(s), bad(b), magnitude(d), magnitude(b)


def decide(invalid, bad_b, norm):
    if invalid:
        return 'revert'
    return not bad_b and norm <= LIMIT


def scalar(t):
    return min(t % Q, (-t) % Q)


def main():
    rng = Random(122893460)
    for j in range(16):
        base = (Q-1)*ONES ^ ((Q-1) << (16*j))
        for x in range(65536):
            assert bool(bad(base | (x << (16*j)))) == (x >= Q)
    for t in range(1-Q,Q):
        x = pair(max(t,0)*ONES, max(-t,0)*ONES, (t % Q)*ONES)
        assert x == (0,0,scalar(t)*ONES,scalar(t)*ONES)
    for _ in range(20000):
        h,s,b = ([rng.randrange(Q) for _ in range(16)] for j in range(3))
        a,d,e,f = pair(pack(h),pack(s),pack(b))
        assert (a,d)==(0,0)
        assert e == pack([scalar(x-y) for x,y in zip(h,s)])
        assert f == pack([scalar(x) for x in b])
    for x in [0,Q-1,Q,32767,32768,65535]:
        for y in [0,Q-1,Q,32767,32768,65535]:
            for z in [0,Q-1,Q,32767,32768,65535]:
                a,b,_,_ = pair(x*ONES,y*ONES,z*ONES)
                for n in [LIMIT-1,LIMIT,LIMIT+1]:
                    expected = 'revert' if max(x,y)>=Q else z<Q and n<=LIMIT
                    assert decide(a,b,n)==expected
    print('1048576 lane guards, 24577 differences, 20000 mixed blocks, 648 decisions passed')


if __name__ == '__main__':
    main()
