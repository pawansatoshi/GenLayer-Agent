"""Route the two factors independently for a cyclic correlation."""
from stage3 import R,U,ROOT,assemble
from stage4 import stride,keys,build
from audit_stage4 import check,model
from stage4_bounds import cost

def swap(n,keep):
    m=U//(2**n+1)
    return f'd1 {m} mask {n} shl {"d2" if keep else "s1"} {n} shr {m} mask union'

def routed(split=False):
    src=stride()
    old='d1 '+swap(32,False)+' '+swap(64,False)
    assert src.count(old)==4
    return src.replace(old,swap(32,True)+(' s1 ' if split else ' ')+swap(64,False))

def emit(name,s):
    k=min(keys(s),key=lambda ks:len(build(ks,s,1)))
    block=build(k,s,1)
    original=(ROOT/'stride-cycle.yul').read_text()
    left,right=original.split('hex"')
    yul=left.replace('StrideCycle',name.title().replace('-','')).replace('stage4.py','pair_routes.py')
    yul+='hex"'+block.hex()+'"'+right.split('"',1)[1]
    if name=='joint-decision':
        high=hex(32768*R)
        old=f'and(iszero(and(badS2,{high})),iszero(gt(total,34034726)))'
        new=f'iszero(or(and(badS2,{high}),gt(total,34034726)))'
        assert old in yul
        yul=yul.replace(old,new)
    print(name, len(block),cost(s))
    check(model(block),True)
    (ROOT/(name+'.yul')).write_text(yul)

if __name__=='__main__':
    emit('direct-route',routed())
    emit('split-route',routed(True))
    emit('joint-decision',routed())
