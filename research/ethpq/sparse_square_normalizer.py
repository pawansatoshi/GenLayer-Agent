"""Research-only exact sparse-square projection. Not an enrolled verifier.

For x = sum(a_i << s_i) with disjoint structurally bounded bit lanes,
x*x = sum(a_i*a_i << 2*s_i) + sum(2*a_i*a_j << (s_i+s_j)).
A projected diagonal at lo is isolated iff all other terms start above
hi or their combined unsigned upper bound is strictly below 2**lo.
Unknown shapes, overlapping diagonals and possible carries are rejected.
The theorem is unconditional: no path assumptions, target IDs or samples.
"""
import z3

def full(n):
    return (1 << n)-1

def support(x, depth=0):
    """Conservative possible-one bit mask. Unknown means every bit."""
    n=x.size()
    if depth>=32:
        return full(n)
    if z3.is_bv_value(x):
        return x.as_long()
    if not z3.is_app(x):
        return full(n)
    k=x.decl().kind()
    c=x.children()
    rec=lambda y:support(y,depth+1)
    if k==z3.Z3_OP_CONCAT:
        out=0
        for y in c:
            out=(out<<y.size())|rec(y)
        return out
    if k==z3.Z3_OP_EXTRACT:
        hi,lo=x.params()
        return (rec(c[0])>>lo)&full(n)
    if k==z3.Z3_OP_ZERO_EXT:
        return rec(c[0])
    if k==z3.Z3_OP_BAND:
        out=full(n)
        for y in c:
            out &= rec(y)
        return out
    if k in (z3.Z3_OP_BSHL,z3.Z3_OP_BLSHR) and z3.is_bv_value(c[1]):
        s=c[1].as_long()
        if s>=n:return 0
        return ((rec(c[0])<<s)&full(n)) if k==z3.Z3_OP_BSHL else rec(c[0])>>s
    return full(n)

def lanes(mask):
    """Maximal contiguous runs of possible-one positions."""
    out=[]
    while mask:
        lo=(mask&-mask).bit_length()-1
        shifted=mask>>lo
        width=0
        while shifted&1:
            width+=1;shifted>>=1
        out.append((lo,width))
        mask &= ~(full(width)<<lo)
    return out

def isolated_diagonal(layout,hi,lo):
    """Return (lane offset,width), or None; all bounds use Python integers."""
    if not (0<=lo<=hi<256) or not 2<=len(layout)<=16:
        return None
    candidates=[(s,w) for s,w in layout if 2*s==lo]
    if len(candidates)!=1:
        return None
    chosen=candidates[0]
    lower=0
    for i,(s,w) in enumerate(layout):
        for j in range(i,len(layout)):
            t,v=layout[j]
            pos=s+t
            if i==j and (s,w)==chosen:
                continue
            if pos>hi:
                continue
            if pos>=lo:
                return None
            lower += ((1 if i==j else 2)*full(w)*full(v))<<pos
            if lower>=1<<lo:
                return None
    return chosen

def normalize_extract(expr):
    """Return an exactly equal BV expression or the original expression."""
    if not z3.is_app_of(expr,z3.Z3_OP_EXTRACT):
        return expr
    hi,lo=expr.params()
    p=expr.arg(0)
    if not z3.is_app_of(p,z3.Z3_OP_BMUL) or p.num_args()!=2 or p.size()>256:
        return expr
    x,y=p.children()
    if not x.eq(y):
        return expr
    lane=isolated_diagonal(lanes(support(x)),hi,lo)
    if lane is None:
        return expr
    s,w=lane
    part=z3.Extract(s+w-1,s,x)
    n=hi-lo+1
    if w<n:part=z3.ZeroExt(n-w,part)
    elif w>n:part=z3.Extract(n-1,0,part)
    return part*part

def inspect(formulas, budget=200000):
    """Read-only inventory of rewritable AST nodes; never returns a verdict."""
    seen=set();stack=list(formulas);matches=[]
    while stack and len(seen)<budget:
        x=stack.pop()
        if x.get_id() in seen:continue
        seen.add(x.get_id())
        replacement=normalize_extract(x)
        if not replacement.eq(x):matches.append((x,replacement))
        stack.extend(x.children())
    return {"visited":len(seen),"matches":len(matches),"truncated":bool(stack)},matches
