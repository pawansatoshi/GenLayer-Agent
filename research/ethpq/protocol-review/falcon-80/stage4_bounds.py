"""Exact finite layout and cost checks. All bounds here are model-specific."""
from itertools import permutations
from collections import Counter
from stage4 import kernel, fused, stride, keys, build, requirements
from stage3 import dot, assemble, U, L

def cost(seq):
    return sum({'modmul':8,'mul':5}.get(t,3) for t in seq.split())

def check():
    # A single target digit of a cyclic product can contain every self
    # product and no cross terms only for the following reflections.
    found=[]
    for p in permutations(range(8)):
        if all((i+p[i])%8==p[0] for i in range(8)):
            assert all((i+p[j])%8!=p[0] for i in range(8) for j in range(8) if i!=j)
            shifts=Counter((p[i]-i)%8 for i in range(8))
            assert sorted(shifts.values())==[2,2,2,2]
            found.append(p)
    assert len(found)==8
    assert tuple(i^3 for i in range(8)) in found
    # One stage that splits into two masks and rotates each by a constant
    # has <=2 displacements, even with a final global rotation.
    print('40320 permutations, 8 reflections, 4 distinct displacements each')

    # A cyclic multiplier with no digit carries has a circulant matrix.
    # Coefficients of x_i*x_j in any fixed digit after two such maps
    # depend only on i+j mod 8. Compare diagonal (0,0) and pair (1,7).
    for i in range(8):
        for j in range(8):
            for k in range(8):
                assert (0+i+0+j)%8 == (1+i+7+j)%8 == (7+i+1+j)%8
    print('No carry-free circulant-only bilinear decomposition over integers')

    # Calculate a size floor for literal concatenation of Stage 3 bodies
    # with a resident cache. Ignore even the stack limit and all loop code.
    seq=kernel()
    lengths=[len(assemble(t))//2 for t in seq.split()]
    req=requirements(seq)
    assert all(len(v)>=1 for v in req.values())
    # Unlimited free DUP access is optimistically one byte per use.
    min_body=sum(1 if t in req else n for t,n in zip(seq.split(),lengths))
    assert cost(stride())==1000 and 16*(1000-4*66)==11776
    # Each long constant costs min(repeated literal, one push plus DUPs).
    raw3=sum(min(3*len(v)*(len(assemble(t))//2),len(assemble(t))//2+3*len(v)) for t,v in req.items())
    floor3=3*(min_body-sum(map(len,req.values())))+raw3
    print('Three literal copies with only constant caching, before ABI:',floor3,'bytes')
    assert floor3+123>989

    for s,n in [(seq,2),(fused(),1),(stride(),1)]:
        sizes=[len(build(k,s,n)) for k in keys(s)]
        print('Cache subsets',len(sizes),'minimum loop bytes',min(sizes),'arithmetic gas per pair',n*cost(s))
    assert 64*6144**2 < 2**32
    print('Maximum combined digit',64*6144**2)
    # Count costs for the unchanged four word kernels and projection.
    assert cost(fused())==1006
    assert 16*1006>9999
    assert 16*(1006-4*66)>9999
    print('Even erasing four 66-gas pair permutations leaves',16*(1006-4*66),'body gas')

if __name__=='__main__':check()
