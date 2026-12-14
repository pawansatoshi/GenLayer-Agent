"""Allow coincident diagonal terms while excluding every mixed product."""
from itertools import combinations
from random import Random
from guard_groups import grouped, RESIDUE
from stage4 import keys, build, U, ROOT, assemble
from stage4_bounds import cost
from audit_stage4 import check, model

M = 65535*(1+2**32)*(1+2**128)
OFFSETS = (0,16,64,80)

def certificate():
    def valid(g):
        return all((a+b-2*c)%8 for a,b in combinations(g,2) for c in g)
    groups = [g for n in range(4,9) for g in combinations(range(8),n) if valid(g)]
    assert len(groups)==12 and max(map(len,groups))==4
    assert (0,1,4,5) in groups and (2,3,6,7) in groups
    assert sum(M<<o for o in OFFSETS)==U
    assert 64*6144**2 < 2**32
    rng=Random(3460)
    for i in range(20000):
        xs=[6144 if i==0 or i==j+1 else 0 if i<=64 else rng.randrange(6145) for j in range(64)]
        acc=0
        for start in range(0,64,16):
            word=sum(x<<(16*j) for j,x in enumerate(xs[start:start+16]))
            acc+=sum(((word&(M<<o))**2%U)>>(2*o) for o in OFFSETS)
        assert ((acc+(acc>>64))&0xffffffff)==sum(x*x for x in xs)
    print('12 maximum groups and 20000 mixed projections passed')

def sequence():
    old=RESIDUE[RESIDUE.index('d1 '+str(U//(2**32+1))):]
    # Stack starts with x. Accumulate the high two groups before shifting.
    square=(f'{U} d2 {M<<80} mask d1 modmul 32 shr '
            f'{U} d3 {M<<64} mask d1 modmul add 128 shr '
            f'{U} d3 {M<<16} mask d1 modmul 32 shr add '
            f'{U} s1 s2 {M} mask d1 modmul add')
    base=' '.join(grouped())
    assert base.count(old)==4
    return base.replace(old,square).replace('96 shr 4294967295 mask','d1 64 shr add 4294967295 mask')

def generate():
    s=sequence()
    _,k=min((len(build(ks,s,1)),ks) for ks in keys(s))
    n=len(k)
    assert n==9
    block=build(k,s,1)
    check(model(block),True)
    cleanup=bytes.fromhex(assemble(f's{n+4} pop pop s{n+1} pop s{n-1} '+'pop '*(n-1)))
    assert block.endswith(cleanup)
    prefix,tail=(ROOT/'live-frame.yul').read_text().split('hex"')
    prefix=prefix.replace('LiveFrame','SharedSquare').replace('live_frame.py','shared_square.py')
    (ROOT/'shared-square.yul').write_text(prefix+'hex"'+block[:-len(cleanup)].hex()+'"'+tail.split('"',1)[1])
    print(cost(s),'body gas per pair')
if __name__=='__main__':
    certificate()
    generate()
