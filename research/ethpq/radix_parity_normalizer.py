"""Independent conservative radix-parity normalizer prototype.

No official checker files are changed. This module rewrites only structurally
certified bit-vector multiplication projections. Unrecognized syntax is left
alone; neither a rewrite nor a test result is an official acceptance verdict.
"""
from collections import Counter
import z3

def ones(n): return (1<<n)-1
def bits(m): return [i for i in range(m.bit_length()) if m>>i&1]

class Normalizer:
    def __init__(self):
        self.support_cache={}
        self.memo={}
        self.geometry_cache={}
        self.convolution_cache={}
        self.stats=Counter()

    def support(self,e):
        """An unconditional overapproximation of possibly nonzero positions."""
        key=e.get_id()
        if key in self.support_cache:return self.support_cache[key][1]
        n=e.size()
        k=e.decl().kind()
        children=e.children()
        out=ones(n)
        if z3.is_bv_value(e):
            out=e.as_long()
        elif k==z3.Z3_OP_BAND:
            for c in children:out &= self.support(c)
        elif k in (z3.Z3_OP_BOR,z3.Z3_OP_BXOR):
            out=0
            for c in children:out |= self.support(c)
        elif k==z3.Z3_OP_CONCAT:
            out=0
            for c in children:out=(out<<c.size())|self.support(c)
        elif k==z3.Z3_OP_EXTRACT:
            hi,lo=e.decl().params()
            out=self.support(children[0])>>lo
        elif k==z3.Z3_OP_ZERO_EXT:
            out=self.support(children[0])
        elif k==z3.Z3_OP_SIGN_EXT:
            w=children[0].size()
            out=self.support(children[0])
            if out & (1<<(w-1)):
                out |= ones(n)^ones(w)
        elif k in (z3.Z3_OP_BSHL,z3.Z3_OP_BLSHR) and z3.is_bv_value(children[1]):
            shift=children[1].as_long()
            a=self.support(children[0])
            out=0 if shift>=n else a<<shift if k==z3.Z3_OP_BSHL else a>>shift
        elif k==z3.Z3_OP_ITE:
            out=self.support(children[1])|self.support(children[2])
        out &= ones(n)
        self.support_cache[key]=(e,out)
        return out

    def geometry(self,mul):
        key=mul.get_id()
        if key in self.geometry_cache:return self.geometry_cache[key][1]
        result=None
        if z3.is_app_of(mul,z3.Z3_OP_BMUL) and mul.num_args()==2:
            a,b=mul.children()
            n=mul.size()
            aa,bb=bits(self.support(a)),bits(self.support(b))
            # In a fixed-width word, terms at or above bit n vanish.
            # Carries only propagate upwards, never back into retained bits.
            # Each retained coefficient c_k lies in [0, counts[k]]. Its
            # occupied interval is [k, k + bit_length(counts[k]) - 1].
            # Disjoint intervals imply no carries BETWEEN coefficients.
            if len(aa)*len(bb)<=8192:
                counts=Counter(i+j for i in aa for j in bb if i+j<n)
                if not aa or not bb:
                    result=("disjoint",0,aa,bb)
                elif counts:
                    occupied=0
                    unsafe=0
                    for k,count in sorted(counts.items()):
                        interval=((1<<count.bit_length())-1)<<k & ones(n)
                        if interval & occupied:
                            break
                        occupied |= interval
                        unsafe |= interval & ~(1<<k)
                    else:
                        # Only higher bits of nontrivial coefficients are
                        # unsafe: all other positions are parity or zero.
                        result=("radix" if unsafe else "disjoint",unsafe,aa,bb)
        self.geometry_cache[key]=(mul,result)
        return result

    def convolution(self,mul,g):
        key=mul.get_id()
        if key in self.convolution_cache:return self.convolution_cache[key][1]
        a,b=mul.children()
        _,_,aa,bb=g
        n=mul.size()
        if len(aa)>len(bb):a,b,aa,bb=b,a,bb,aa
        terms=[z3.SignExt(n-1,z3.Extract(i,i,a)) & (b<<i) for i in aa]
        if not terms:result=z3.BitVecVal(0,n)
        else:
            while len(terms)>1:
                terms=[terms[i]^terms[i+1] if i+1<len(terms) else terms[i] for i in range(0,len(terms),2)]
            result=terms[0]
        self.convolution_cache[key]=(mul,result)
        return result

    def projected(self,mul,mask):
        g=self.geometry(mul)
        if g is None:return None
        kind,unsafe,_,_=g
        if mask & unsafe:return None
        self.stats[kind]+=1
        return self.convolution(mul,g)

    def rewrite(self,root):
        stack=[root]
        while stack:
            e=stack[-1];key=e.get_id()
            if key in self.memo:stack.pop();continue
            children=e.children()
            todo=[c for c in children if c.get_id() not in self.memo]
            if todo:stack.extend(todo);continue
            stack.pop()
            new=[self.memo[c.get_id()][1] for c in children]
            out=e if not children or all(a.eq(b) for a,b in zip(children,new)) else e.decl()(*new)
            if z3.is_bv(out) and z3.is_app(out):
                k=out.decl().kind()
                if k==z3.Z3_OP_BMUL:
                    g=self.geometry(out)
                    if g is not None and g[0]=="disjoint":
                        self.stats["disjoint"]+=1
                        out=self.convolution(out,g)
                elif k==z3.Z3_OP_BAND:
                    cs=out.children()
                    constants=[x for x in cs if z3.is_bv_value(x)]
                    if constants:
                        mask=ones(out.size())
                        for c in constants:mask &= c.as_long()
                        replacements=[]
                        for x in cs:
                            v=self.projected(x,mask) if z3.is_app_of(x,z3.Z3_OP_BMUL) else None
                            replacements.append(x if v is None else v)
                        if any(not a.eq(b) for a,b in zip(cs,replacements)):
                            out=out.decl()(*replacements)
                elif k==z3.Z3_OP_EXTRACT:
                    hi,lo=out.decl().params()
                    x=out.arg(0)
                    if z3.is_app_of(x,z3.Z3_OP_BMUL):
                        v=self.projected(x,ones(hi-lo+1)<<lo)
                        if v is not None:out=z3.Extract(hi,lo,v)
            self.memo[key]=(e,out)
        return self.memo[root.get_id()][1]
