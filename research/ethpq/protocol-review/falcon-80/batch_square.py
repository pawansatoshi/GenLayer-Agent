"""Batch cyclic square columns before alignment."""
from shared_square import M, U, ROOT, build, keys, assemble, model, check, cost
from guard_groups import grouped, DELTA, RESIDUE, guard

def columns(n):
    # x0,...,xn-1 -> aligned sum. The first three columns keep every input.
    a=[]
    for i,o in enumerate((80,64,16,0)):
        for j in range(n):
            if o:
                a.append(f'{U} d{2+j+int(i>0)+int(j>0)} {M<<o} mask d1 modmul')
                if j:a.append('add')
            else:
                a.append(f'{U} s1 s2 {M} mask d1 modmul add')
        if o==80:a.append('32 shr')
        if o==64:a.append('add 128 shr')
        if o==16:a.append('32 shr add')
    return ' '.join(a)

def sequence(n):
    words=list(grouped())
    cut='d1 '+str(U//(2**32+1))
    h=DELTA.split(cut)[0].strip()
    b=RESIDUE.split(cut)[0].strip()
    a=[words[0],guard(4,6),h,'s2',h]
    if n==2:
        a.extend([columns(2),'d3 1056 add load d4 1024 add load',guard(2,6),b,'s1',b,columns(2),'add'])
    else:
        a.extend(['d4 1056 add load d5 1024 add load',guard(2,7),b,'s1',b,columns(4)])
    return ' '.join(a+['d1 64 shr add 4294967295 mask add s1 64 add s1'])

if __name__=='__main__':
    for n in (2,4):
        s=sequence(n)
        size,k=min((len(build(ks,s,1)),ks) for ks in keys(s))
        print(n,size,len(k),cost(s))
        check(model(build(k,s,1)),True)

def certificate():
    from random import Random
    rng=Random(15629)
    assert 4*4*4*6144**2<2**32-1
    for i in range(20000):
        xs=[6144 if i==0 or i==j+1 else 0 if i<=64 else rng.randrange(6145) for j in range(64)]
        words=[sum(x<<(16*p) for p,x in enumerate(xs[k:k+16])) for k in range(0,64,16)]
        for n in (2,4):
            total=0
            for k in range(0,4,n):
                def col(o):
                    return sum((w&(M<<o))**2%U for w in words[k:k+n])
                total+=((col(64)+(col(80)>>32))>>128)+(col(16)>>32)+col(0)
            assert total<=U and ((total+(total>>64))&0xffffffff)==sum(x*x for x in xs)
    print('40000 batched projections passed')

def generate(n):
    s=sequence(n)
    _,k=min((len(build(ks,s,1)),ks) for ks in keys(s))
    assert len(k)==9
    block=build(k,s,1)
    cleanup=bytes.fromhex(assemble('s13 pop pop s10 pop s8 '+'pop '*8))
    assert block.endswith(cleanup)
    prefix,tail=(ROOT/'shared-square.yul').read_text().split('hex"')
    name={2:'Twin',4:'Quad'}[n]
    prefix=prefix.replace('SharedSquare',name+'Square').replace('shared_square.py','batch_square.py')
    (ROOT/(name.lower()+'-square.yul')).write_text(prefix+'hex"'+block[:-len(cleanup)].hex()+'"'+tail.split('"',1)[1])

if __name__=='__main__':
    certificate()
    for n in (2,4):generate(n)
