"""Finite search for two or three masked products with independent factors."""
from itertools import product
def solve(n):
    from collections import Counter
    from itertools import combinations
    lim=1<<n
    def dot(w,x):return sum(a*b for a,b in zip(w,x))
    def vec(a):return tuple((a>>j)&1 for j in range(n))
    def cross(x,y):return tuple(a*b+c*d for a,b,c,d in zip(vec(x[0]),vec(y[1]),vec(x[1]),vec(y[0])))
    def det(m):
        if len(m)==1:return m[0][0]
        return sum((-1)**i*m[0][i]*det([r[:i]+r[i+1:] for r in m[1:]]) for i in range(len(m)))
    zero=list(product(range(3),repeat=n))[1:]
    one=list(product(range(2),repeat=n))[1:]
    pats=set()
    for rows in combinations(zero,n):
        d=det(rows)
        if not d:continue
        # All binary rows can either be 0 or 1
        for rhs in product(*[(0,1) if max(r)<=1 else (0,) for r in rows]):
            if not any(rhs):continue
            w=tuple(det([r[:i]+(b,)+r[i+1:] for r,b in zip(rows,rhs)]) for i in range(n))
            pats.add((tuple(x for x in zero if dot(w,x)==0),tuple(x for x in one if dot(w,x)==d)))
    assert len(pats)=={2:11,3:332}[n]
    vals=[(a,b) for a in range(1,lim) for b in range(1,lim) if a&b]
    first=[(a,b) for a,b in vals if a&b==a and a&(a+1)==0 and b&(b+1)==0]
    u={x:sum(1<<j for j,p in enumerate(pats) if vec(x[0]&x[1]) in p[1]) for x in vals}
    z={r:sum(1<<j for j,p in enumerate(pats) if r in p[0]) for r in zero}
    z[(0,)*n]=(1<<len(pats))-1
    c={(x,y):z[cross(x,y)] for x in vals for y in vals}
    cnt=Counter()
    def search(a,f):
        k=len(a)
        cnt[k]+=1
        if k==16:
            raise AssertionError(a)
        for x in (vals if k else first):
            h=f.copy();h[k%8]&=u[x]
            if not h[k%8]:continue
            for j,y in enumerate(a):
                v=c[x,y]
                h[(j+k)//2%8]&=v
                h[(j+k+1)//2%8]&=v
                if not h[(j+k)//2%8] or not h[(j+k+1)//2%8]:break
            else:
                if search(a+[x],h):return True
    search([],[(1<<len(pats))-1]*8)
    print(n,"products",len(pats),"patterns",dict(cnt))
    assert max(cnt)=={2:4,3:9}[n]
if __name__=="__main__":
    solve(2)
    solve(3)
