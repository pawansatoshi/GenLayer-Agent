"""Enumerate direct cyclic square layouts with no diagonal aliasing."""
from itertools import combinations
for n in range(5,10):
    def eligible(g):
        return all((2*x-a-b)%n for x in g for a in g for b in g if (x,x)!=(a,b))
    for k in range(n,0,-1):
        groups=[g for g in combinations(range(n),k) if eligible(g)]
        if groups:
            print(n,k,len(groups),groups[0])
            break
    if n==8:
        # Can both triples share one projection after adding their squares?
        assert k==3
        lanes=set(range(n))
        partitions=[]
        for a,b in combinations(groups,2):
            if set(a)&set(b):continue
            c=lanes-set(a)-set(b)
            if not eligible(c):continue
            partitions.append((a,b,c))
            assert {2*i%n for i in a}!={2*i%n for i in b}
        print('eight-digit partitions',len(partitions))
