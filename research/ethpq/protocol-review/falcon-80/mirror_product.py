"""Dense correlation with exact central carry recovery, no opcode substitutions."""
from stage3 import ROOT, R, U, OPS, assemble
from pair_routes import swap
from guard_groups import DELTA, RESIDUE, guard
from stage4 import keys, build
from mirror_identity import M
from audit_stage4 import model
import audit_stage3 as local

# Extend only the supplementary local interpreter for the new arithmetic.
# The competition interpreter and all verification settings are unchanged.
def local_check(code,synthetic=False):
    return local.check(code,synthetic)

def reverse():
    return ' '.join([swap(16,True),swap(32,False),swap(64,False),'d1 128 shl s1 128 shr union'])

def pair():
    # x,rev(x) => low product and residue modulo U
    return reverse()+f' {U} d3 d3 modmul s2 mul'

def recover():
    # Convert (r,l) to (h,l) using h = r-l-[r<l] mod 2^256.
    yield 'd2 d2 lt s1 sub d2 s1 sub'
    # Add M times 2^224 before subtracting the low 240 bits.
    # Instead use 2^223 to leave ample headroom for h.
    yield f'{M<<223} add d2 {2**240-1} mask s1 sub {M} s1 rem'
    # tag,l => incoming, outgoing*B,l => raw digit + outgoing*B - incoming
    yield 'd1 65535 mask 16 shl s1 16 shr s2 240 shr add sub'

def body():
    # One triple per iteration. Each product can be decoded independently.
    yield 'd2 load d3 2048 add load'
    yield guard(2,4)
    yield DELTA.split('d1 '+str(U//(2**32+1)))[0]
    yield pair()
    yield 's1'
    yield from recover()
    yield 'd3 1024 add load'
    yield guard(1,5)
    yield RESIDUE.split('d1 '+str(U//(2**32+1)))[0]
    yield pair()
    yield 's1'
    yield from recover()
    yield 'add add s1 32 add s1'

def emit():
    OPS['rem']=6
    seq=' '.join(body())
    k=min(keys(seq),key=lambda ks:len(build(ks,seq,1)))
    block=build(k,seq,1)
    print('internal bytes',len(block))
    local_check(model(block),True)
    src=(ROOT/'joint-decision.yul').read_text()
    a,b=src.split('hex"')
    a=a.replace('JointDecision','MirrorProduct').replace('pair_routes.py','mirror_product.py')
    (ROOT/'mirror-product.yul').write_text(a+'hex"'+block.hex()+'"'+b.split('"',1)[1])

if __name__=='__main__':emit()

def combined():
    # l2,r2,l1,r1 => l2+l1 (wrapped),r2,r1 => (r1+r2) mod U,low
    raw=list(body())
    yield from raw[:4]
    yield 'd4 1024 add load'
    yield guard(1,6)
    yield RESIDUE.split('d1 '+str(U//(2**32+1)))[0]
    yield pair()
    yield f's1 s2 add s2 {U} s2 modsum'
    yield from recover()
    yield 'add s1 32 add s1'

def emit_combined():
    # Local scheduling uses the same arity for ADDMOD and MULMOD.
    # The assembler emits the chosen instruction directly.
    from stage4 import depth
    from stage3 import assemble
    OPS['rem']=6
    OPS['modsum']=8
    seq=' '.join(combined())
    shape=seq.replace('modsum','modmul')
    k=min(keys(shape),key=lambda ks:len(build(ks,shape,1)))
    prefix=bytes.fromhex(assemble(' '.join(k[::-1])+' 0 0 4 0'))
    start=bytes([88,97])+(5+len(prefix)).to_bytes(2,'big')+bytes([1])+prefix
    ops=[]
    for t,(_,h) in zip(seq.split(),depth(shape),strict=True):
        ops.append('d'+str(h+k.index(t)+1) if t in k else t)
    n=len(k)
    block=start+bytes([91])+bytes.fromhex(assemble(' '.join(ops)+f' 1028 d3 lt d{n+6}'))+bytes([87])
    block+=bytes.fromhex(assemble(f's{n+4} pop pop s{n+1} pop s{n-1} '+'pop '*(n-1)))
    src=(ROOT/'mirror-product.yul').read_text().replace('MirrorProduct','MirrorSum')
    a,b=src.split('hex"')
    (ROOT/'mirror-sum.yul').write_text(a+'hex"'+block.hex()+'"'+b.split('"',1)[1])
    return block

if __name__=='__main__':local_check(model(emit_combined()),True)
