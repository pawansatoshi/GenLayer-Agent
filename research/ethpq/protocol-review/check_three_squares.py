"""Exact search for three overlapping binary masks with linear cancellation."""
from itertools import product
from collections import Counter

def patterns():
    # Choose a nonsingular square subsystem after setting free coordinates
    # to zero. Each determinant has at most six terms in {-1,0,1}.
    signatures=set()
    for a,b,c in product(range(-6,7),repeat=3):
        values=[a*(x&1)+b*((x>>1)&1)+c*(x>>2) for x in range(8)]
        zero=sum(1<<x for x,v in enumerate(values) if v==0)
        for d in range(1,7):
            one=sum(1<<x for x,v in enumerate(values) if v==d)
            if one:
                signatures.add((zero,one))
    return sorted(signatures)

def search():
    sig=patterns()
    zero,one=[[sum(1<<j for j,p in enumerate(sig) if p[q]>>mask&1)
               for mask in range(8)] for q in (0,1)]
    reached=Counter()
    def visit(lanes,options):
        n=len(lanes)
        reached[n]+=1
        if n==16:
            raise AssertionError(lanes)
        # The first lane may use any number of masks. Permute their names.
        for x in ((1,3,7) if not n else range(1,8)):
            f=options.copy()
            f[n%8]&=one[x]
            for j,y in enumerate(lanes):
                f[((n+j)//2)%8]&=zero[x&y]
                f[((n+j+1)//2)%8]&=zero[x&y]
            if all(f):
                visit(lanes+[x],f)
    visit([],[(1<<len(sig))-1]*8)
    print(len(sig),'patterns, surviving prefixes',dict(reached))
    assert max(reached)==8

if __name__=='__main__':
    search()
