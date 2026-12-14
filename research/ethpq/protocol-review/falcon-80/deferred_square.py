"""Use independent 64-bit sums, then fold them once after the loop."""
from random import Random
from batch_square import sequence, ROOT, build, keys, assemble, model, check, cost

MASK=(1+(1<<64))*0xffffffff
DIVISOR=(1<<64)-1

def certificate():
    assert 64*6144**2 < 2**32
    assert 1024*6144**2 < DIVISOR
    rng=Random(14765)
    for i in range(20000):
        acc=ref=0
        for _ in range(16):
            lo,hi=[32*6144**2 if not i else rng.randrange(32*6144**2+1) for _ in range(2)]
            noisy=lo+(rng.getrandbits(32)<<32)+(hi<<64)+(rng.getrandbits(160)<<96)
            acc+=noisy&MASK
            ref+=lo+hi
        assert acc%DIVISOR==ref==((acc*(1+(1<<64)))>>64)&DIVISOR
    print('20000 dual accumulators passed')

def generate(transform=None):
    original=sequence(4)
    s=original.replace('d1 64 shr add 4294967295 mask',f'{MASK} mask')
    assert cost(s)==878
    if transform:
        s=transform(s)
        assert cost(s)==866
    size,k=min((len(build(ks,s,1)),ks) for ks in keys(s))
    print(size,len(k))
    assert len(k)==9
    block=build(k,s,1)
    cleanup=bytes.fromhex(assemble('s13 pop pop s10 pop s8 '+'pop '*8))
    assert block.endswith(cleanup)
    # Explicitly compute MOD before returning the three values to the synthetic model.
    from stage3 import OPS
    OPS['mod']=6
    check(model(block+bytes.fromhex(assemble(f's2 {DIVISOR} s1 mod s2'))),True)
    prefix,tail=(ROOT/'quad-square.yul').read_text().split('hex"')
    prefix=prefix.replace('QuadSquare','DeferredSquare').replace('batch_square.py','deferred_square.py')
    tail=tail.split('"',1)[1].replace('gt(total,',f'gt(mod(total,{DIVISOR}),')
    filename='deferred-square.yul'
    if transform:
        prefix=prefix.replace('DeferredSquare','StackedModuli').replace('deferred_square.py','stacked_moduli.py')
        filename='stacked-moduli.yul'
    (ROOT/filename).write_text(prefix+'hex"'+block[:-len(cleanup)].hex()+'"'+tail)

if __name__=='__main__':
    certificate()
    generate()
