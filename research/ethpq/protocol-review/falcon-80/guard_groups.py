"""Construct equivalent raw-guard groups over a 64-byte stride."""
from stage3 import R,U,ROOT
from stage4 import build,keys
from pair_routes import routed,cost
from audit_stage4 import check,model
from stage3 import fold

REF=routed()
DELTA=REF[REF.index('sub '):REF.index(' d3 1024')]
RESIDUE=REF[REF.index(str(2047*R)+' add d1 13'):REF.index(' add d3 32')]
END=REF[REF.index('96 shr 4294967295'):]

def guard(n,depth):
    # Input: n raw words on top. Move the accumulated flags above them
    # and restore the original raw operand positions before centering.
    a=[f's{depth}']
    for j in [depth+1]+list(range(2,n+1)):
        a.extend([f'd{j} union d{j} {20479*R} add union'])
    a.append(f's{depth}')
    return ' '.join(a)

def grouped():
    # h0,s0,h1,s1,total,p,inv,bad. Check all four words first.
    yield 'd2 32 add load d3 2080 add load d4 load d5 2048 add load'
    yield guard(4,6)
    yield DELTA
    # e0,h1,s1 => s1,h1,e0. Squaring removes the change in sign.
    yield 's2'
    yield DELTA
    yield 'add'
    # b0,b1,e,total,p,inv,bad
    yield 'd3 1056 add load d4 1024 add load'
    yield guard(2,6)
    yield RESIDUE
    yield 's1'
    yield RESIDUE
    yield 'add add'
    yield END

def emit(name,s):
    candidates=[(len(build(k,s,1)),k) for k in keys(s)]
    size,k=min(candidates)
    block=build(k,s,1)
    left,right=(ROOT/'joint-decision.yul').read_text().split('hex"')
    src=left.replace('pair_routes.py','guard_groups.py').replace('JointDecision',name.title().replace('-',''))
    src+='hex"'+block.hex()+'"'+right.split('"',1)[1]
    print(name,cost(s),size,len(candidates),flush=True)
    check(model(block),True)
    (ROOT/(name+'.yul')).write_text(src)
    return block

if __name__=='__main__':emit('joint-guard',' '.join(grouped()))

def staged():
    s=' '.join(grouped())
    norm=DELTA.split('sub ',1)[1]
    return s.replace(DELTA+' s2 '+DELTA,'sub s2 sub '+norm+' s1 '+norm)

def half():
    # Combine only the b guards. Keep both projected differences live.
    a,b=REF.split(' d3 1024 add load',1)
    c=b.split(' add d3 32 add load ',1)[1].split(' d4 1056 add load',1)[0]
    tail=' '.join(grouped()).split('d3 1056 add load',1)[1]
    return a+' d3 32 add load '+c+' add d3 1056 add load'+tail

if __name__=='__main__':
    emit('staged-guard',staged())
    emit('paired-b',half())
