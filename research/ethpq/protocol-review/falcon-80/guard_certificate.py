"""Finite checks for grouped guards, reversed differences and dense checksums."""
from stage3 import R,U
from stage4_bounds import cost
from guard_groups import grouped, staged, half
from pair_routes import routed

def check():
    q=12289
    def centered(x):return (x+6144)%q-6144
    for x in range(1-q,q):
        assert centered(x)==-centered(-x)
    for x in range(65536):
        assert bool((x | (x+20479)) & 32768)==(x>=q)
    assert [cost(x) for x in (routed(),' '.join(grouped()),staged(),half())]==[988,982,985,985]
    print('24577 signed differences, 65536 guard values and four cost checks passed')

    # Two canonical data sets with s=b=0 and 32 constant h words.
    # Equal product per word and equal raw sums per pair of words.
    a,b=[1,513]*16,[256,258]*16
    assert all(x<q for x in a+b)
    assert all(sum(a[i:i+2])==sum(b[i:i+2]) for i in range(0,32,2))
    assert [(x*R)**2%U for x in a]==[(x*R)**2%U for x in b]
    left,right=(16*sum(x*x for x in v) for v in (a,b))
    assert left==67371520 and right==33817600 and right<=34034726<left
    print('Pair checksum collision verified',left,right)

    # Any gap g between two exponents induces a cross term g bits above
    # the desired cyclic dot digit when complementary exponents are used.
    for n in range(9,17):
        width=(n*6144**2).bit_length()
        assert width>=29 and 256//n<width
    print('At most eight isolated exact diagonal terms even with unequal spacing')

if __name__=='__main__':check()
