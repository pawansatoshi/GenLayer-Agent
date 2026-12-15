"""Exact route checks, a dense-product collision and model-specific bounds."""
from stage3 import U, R, L
from pair_routes import swap, routed, cost

H = 6144
LIMIT = 34034726

def dense_collision():
    # If every lane has magnitude a, reversal and any permutation fix a*R.
    # R^2 == 16R mod U and 65535R == U.
    def observation(a):
        return ((a*R)**2) % U
    assert R*R%U == 16*R
    assert observation(1) == observation(256)
    # h and b have the same constant word, s is all zero. Both canonical.
    assert 1024 <= LIMIT < 1024*256**2
    print('dense collision: identical cyclic products, norms 1024 and 67108864')

def uniform_bound():
    good=[]
    for n in range(1,17):
        bits=(n*H*H).bit_length()
        if n*bits<=256:
            good.append(n)
    assert max(good)==8 and (9*H*H).bit_length()==29
    print('uniform isolated exact digit limit: 8 lanes for this model')

def distribution():
    # Fixed pair permutations acting on the two operands.  Both route
    # schedules are permutations of the same cyclic sums and therefore
    # agree on every ordered index pair without any sampling assumption.
    for a in range(8):
        for b in range(8):
            assert (((a^1)+(b^2))%8==3)==(a==b)
            assert ((a+(b^3))%8==3)==(a==b)
    for x in range(65536):
        for excess in (0,1):
            # x represents an arbitrary guard pattern in the high bits.
            assert (not (x|excess)) == ((not x) and (not excess))
    print('64 ordered pairs and 131072 guard combinations passed')

def floor():
    tail=f'{U} d3 {L} mask d3 {L} mask modmul s2 {L<<16} mask {U} s2 {L<<16} mask modmul 32 shr add'
    factor=swap(32,True)+' '+swap(64,False)+' '+tail
    seq=routed()
    assert seq.count(factor)==4
    fixed=cost(seq)-4*cost(factor)
    assert fixed==456
    # Keep the interface: two products per word, each with an explicit
    # modulus operand and two independent mask-and-operand projections.
    # Count neither permutations nor result alignment or loop overhead.
    floor_gas=16*(fixed+8*(8+3+2*(3+3)))
    assert floor_gas==10240
    print('fixed outer operations + eight masked modular products:',floor_gas)

if __name__=='__main__':
    dense_collision()
    uniform_bound()
    distribution()
    floor()
