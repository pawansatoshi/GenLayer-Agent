"""Independent arithmetic checks for eser07's Falcon proof proposal (issue #280).
Source: https://github.com/eser07/pq-ratchets/tree/972890c9163da3de97909d6408309c316f8c6551/review/falcon-normalize512
No checker changes, no EVM equivalence verdict; pure Python integer arithmetic.
"""
import json
import random

Q, C, B = 12289, 6144, 34034726
RADIX, WORD = 1 << 32, 1 << 256
CAP = 1024 * C * C


def centered(v):
    r = v % Q
    return min(r, Q-r)


def reduced(v, shift, n):
    x = v + shift
    flags = [x + 32768 - j*Q for j in range(1, n+1)]
    assert all(0 <= y < 65536 for y in flags)
    correction = Q * sum(y >> 15 for y in flags)
    assert 0 <= correction <= x < 65536
    u = x - correction
    assert 0 <= u < Q
    assert u * (Q-1-u) == C*C - centered(v)**2
    return u


def pack(lanes):
    return sum(v << (32*i) for i,v in enumerate(lanes))


def run():
    n = 0
    for lo, shift, count in [(1-Q,Q+C,2),(0,C,1)]:
        for v in range(lo,Q):
            reduced(v,shift,count)
            n += 1
    bounds = [sum(4*(C*C if i==j else (Q-1)**2) for i in range(8) for j in range(8) if i+7-j==k) for k in range(15)]
    assert max(bounds) < RADIX
    assert bounds[7]*32 == CAP
    # Four independent 8-lane products per packed term, with a fixed seed.
    rng = random.Random(280)
    cases = [[0]*32,[Q-1]*32,[C]*32,[0,Q-1]*16,[C-1,C+1]*16]
    cases += [[rng.randrange(Q) for _ in range(32)] for _ in range(10000)]
    for values in cases:
        groups = [values[i:i+8] for i in range(0,32,8)]
        products = sum(pack(g)*pack([Q-1-x for x in reversed(g)]) for g in groups)
        digit = ((products % WORD) >> 224) & (RADIX-1)
        assert digit == sum(x*(Q-1-x) for x in values)
    # Boundary checks of half-word rotation and threshold complement.
    R = 1 << 128
    for x in [0,1,R-1,R,R+1,WORD-2]+[rng.randrange(WORD-1) for _ in range(10000)]:
        assert (x*R)%(WORD-1) == ((x%R)*R+x//R)
    for norm in [0,B-1,B,B+1,CAP-1,CAP]:
        assert (norm<=B) == (CAP-norm>=CAP-B)
    assert 5833**2+54**2+89**2 == B
    return {'lane_reduction_cases':n,'packed_product_cases':len(cases),'rotation_cases':10006,'threshold_boundary_cases':6,'max_convolution_digit_bound':max(bounds),'radix':RADIX,'carry_margin':RADIX-max(bounds),'arithmetic_checks_passed':True,'official_equivalence':False,'checker_integration_tested':False}


if __name__ == '__main__':
    print(json.dumps(run(),indent=2))
