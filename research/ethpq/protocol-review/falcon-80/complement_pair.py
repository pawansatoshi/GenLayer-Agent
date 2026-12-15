"""Test coupled range checks and modular reduction against cache-only changes."""
from stage3 import R,U,OPS,assemble,ROOT
from stage4 import build,keys
from deferred_square import sequence,MASK,DIVISOR,check,model,cost
from stacked_moduli import transform

def certificate():
    for x in range(65536):
        assert bool((x|(20479+x))&32768)==(x>12288)
        assert bool((x|(12288-x))&32768)==(x>12288)
    for t in range(-12288,12289):
        z=32767+t
        a=z-12289*(z>>15)-18431
        assert 2048<=a<=14336
        y=(a^(16383*(a>>13)))-2047
        assert y==min(t%12289,(-t)%12289)
    print('65536 inputs per guard and 24577 differences passed')

def base():
    return transform(sequence(4).replace('d1 64 shr add 4294967295 mask',f'{MASK} mask'))

def coupled():
    # Put the first transformed word in the old range slot.
    ops=[f'd2 load d1 {12288*R} sub s4 union d4 union']
    for i,offset in enumerate((32,2080,2048),1):
        bias=f'{12288*R} sub' if i<2 else f'{20479*R} add'
        addr=f'd{2+i}'+(f' {offset} add' if offset else '')
        ops.append(f'{addr} load d1 {bias} s2 union d2 union')
    # inv,H0,H1,S1,total,p,S0,bad -> S0,H0,H1,S1,total,p,inv,bad
    ops.append('s6')
    tail=base().split(' d4 1056 add load',1)[1].strip()
    fold=f'd1 13 shr {R} mask 16383 mul xor {U+1-2047*R} add'
    norm=f'add d1 15 shr {R} mask {U+1-12289} mul add {U+1-18431*R} add {fold}'
    return ' '.join(ops+[norm,'s2',norm,'d4 1056 add load',tail])

def generate(s,name,n):
    size,k=min((len(build(ks,s,1)),ks) for ks in keys(s) if len(ks)==n)
    print(name,size,n,cost(s))
    block=build(k,s,1)
    cleanup=bytes.fromhex(assemble(f's{n+4} pop pop s{n+1} pop s{n-1} '+'pop '*(n-1)))
    assert block.endswith(cleanup)
    OPS['mod']=6
    check(model(block+bytes.fromhex(assemble(f's2 {DIVISOR} s1 mod s2'))),True)
    prefix,tail=(ROOT/'stacked-moduli.yul').read_text().split('hex"')
    prefix=prefix.replace('StackedModuli',name.title().replace('-','')).replace('stacked_moduli.py','complement_pair.py')
    for i in range(n,9):
        prefix=prefix.replace(f'constant{i}, ','')
    prefix=prefix.replace('verbatim_0i_14o',f'verbatim_0i_{n+5}o')
    (ROOT/(name+'.yul')).write_text(prefix+'hex"'+block[:-len(cleanup)].hex()+'"'+tail.split('"',1)[1])

if __name__=='__main__':
    certificate()
    generate(base(),'compact-frame',8)
    generate(coupled(),'complement-pair',8)
