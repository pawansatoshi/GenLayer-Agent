"""Generate and cost exact stack schedules, preserving Stage 3 ABI and decisions."""
from stage3 import U,L,R,assemble,OPS,ROOT,steps,dot
from collections import defaultdict

def kernel():
    s=' '.join(steps()).replace("12289 mul s1 sub",f"{U+1-12289} mul add")
    tail=f'{U} d3 {L} mask d3 {L} mask modmul s2 {L<<16} mask {U} s2 {L<<16} mask modmul 32 shr add'
    return s.replace(dot(),dot().split('d1 128')[0]+tail).replace('add 224 shr','add 96 shr 4294967295 mask')

def depth(seq):
    h=4
    for t in seq.split():
        yield t,h
        if t=='modmul':h-=2
        elif t=='load' or t.startswith('s') and t[1:].isdigit():pass
        elif t in OPS and not t.startswith('d'):h-=1
        else:h+=1
        assert h>=4
    assert h==4

def requirements(seq):
    out=defaultdict(list)
    for t,h in depth(seq):
        if t.isdigit() and int(t)>2**32:out[t].append(h)
    return out

if __name__=='__main__':
    for k,v in requirements(kernel()).items():print(hex(int(k))[:12],v)

def build(keys,seq,repeat=2):
    prefix=bytes.fromhex(assemble(' '.join(keys[::-1])+' 0 0 4 0'))
    start=bytes([0x58,0x61])+(5+len(prefix)).to_bytes(2,'big')+bytes([1])+prefix
    ops=[]
    for t,h in depth(seq):
        if t in keys:
            n=h+keys.index(t)+1
            assert n<=16
            ops.append('d'+str(n))
        else:ops.append(t)
    body=bytes.fromhex(assemble(' '.join(ops)))
    k=len(keys)
    loop=bytes([0x5b])+body*repeat+bytes.fromhex(assemble(f'1028 d3 lt d{k+6}'))+bytes([0x57])
    end=bytes.fromhex(assemble(f's{k+4} pop pop s{k+1} pop s{k-1} '+'pop '*(k-1)))
    return start+loop+end

def keys(seq):
    req=requirements(seq)
    order=sorted(req,key=lambda t:-max(req[t]))
    for n in range(5,11):
        import itertools
        for ks in itertools.combinations(order,n):
            if all(max(req[t])+i+1<=16 for i,t in enumerate(ks)):
                yield ks

if __name__=='__main__':
    s=kernel()
    print(min((len(build(k,s)),len(k)) for k in keys(s)))

def fused():
    # Postpone digit projection until both block products have been added.
    a=kernel().rsplit(' 96 shr',1)[0]
    # The unprojected sum is on top of the previous loop frame during B.
    # Extend the three loads and guard accesses over the extra word.
    b=a.replace('d2 load d3 2048 add load s4 d2 union d5 union d2',
                'd3 load d4 2048 add load s5 d2 union d6 union d2')
    b=b.replace('add union d5','add union d6').replace('union s4 sub','union s5 sub')
    b=b.replace('d3 1024 add load s5 d6 union d6','d4 1024 add load s6 d7 union d7')
    b=b.replace('union s5 '+str(2047*R),'union s6 '+str(2047*R))
    return a+' s2 32 add s2 '+b+' add 96 shr 4294967295 mask add s1 32 add s1'

def generate(name,s,repeat):
    # The same depth-sorted order gives all feasible subsets since
    # a constant with higher peak depth has an earlier deadline.
    best=min((len(build(k,s,repeat)),k) for k in keys(s))
    block=build(best[1],s,repeat)
    src=(ROOT/'negative-cycle.yul').read_text()
    src=src.replace('NegativeCycle',name.title().replace('-',''))
    src=src.replace('stage3.py closed()','stage4.py')
    a,b=src.split('hex"')
    code=a+'hex"'+block.hex()+'"'+b.split('"',1)[1]
    (ROOT/(name+'.yul')).write_text(code)
    print(name,len(block),'block bytes',len(best[1]),'cached words')
    return block

if __name__=='__main__':
    generate('double-cycle',kernel(),2)
    generate('fused-cycle',fused(),1)

def stride():
    # Keep the base pointer fixed for the pair. All second-word addresses
    # use a +32 displacement. The new loop increment is exactly 64.
    a,b=fused().split(' s2 32 add s2 ')
    b=b.replace('d3 load d4 2048','d3 32 add load d4 2080')
    b=b.replace('d4 1024 add load','d4 1056 add load')
    b=b.replace('s1 32 add s1','s1 64 add s1')
    return a+' '+b

if __name__=='__main__':
    generate('stride-cycle',stride(),1)
