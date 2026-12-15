"""Exhaust a restricted class of carry-free masked-square projections."""
from itertools import combinations

WIDTH = 26
assert (6144**2).bit_length() == WIDTH

def five(n,k):
    # 2^n = 2^k modulo 2^n-2^k. Test reduced monomial starts.
    r=[j if j<n else k+(j-k)%(n-k) for j in range(0,481,16)]
    t=r[::2]
    ok=[i for i,d in enumerate(t) if d+WIDTH<=n]
    if len(ok)<5:
        return
    # Each new pair must preserve all old diagonal windows and its
    # own two. Future diagonals must also avoid this pair's cross term.
    allowed=[0]*16
    for i,j in combinations(ok,2):
        p=r[i+j]
        if t[i]!=t[j] and abs(t[i]-t[j])<WIDTH:
            continue
        if min(abs(p-t[i]),abs(p-t[j]))>=WIDTH:
            allowed[i]|=1<<j
    def visit(group,remaining):
        if len(group)==5:
            return group
        while remaining.bit_count()>=5-len(group):
            bit=remaining&-remaining
            remaining-=bit
            i=bit.bit_length()-1
            if any(abs(t[i]-r[a+b])<WIDTH or abs(t[a]-r[i+b])<WIDTH
                   or abs(t[b]-r[i+a])<WIDTH for a,b in combinations(group,2)):
                continue
            answer=visit(group+(i,),remaining&allowed[i])
            if answer:
                return answer
    return visit((),sum(1<<i for i in ok))

if __name__=='__main__':
    tested=0
    for n in range(WIDTH,257):
        for k in range(n):
            found=five(n,k)
            assert not found,(n,k,found)
            tested+=1
    print(tested,'folding moduli, zero admissible five-lane groups')
