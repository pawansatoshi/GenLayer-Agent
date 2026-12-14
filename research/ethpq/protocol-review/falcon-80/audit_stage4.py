"""Test the generated loop separately from the stock runtime audit."""
from stage4 import generate, kernel, fused, stride
from stage3 import R, assemble
from audit_stage3 import check,LIMIT

def model(block):
    high=32768*R
    return block+bytes.fromhex(assemble(f'{high} mask zero s1 {high} mask zero mask s1 {LIMIT} s1 gt zero mask 0'))+bytes.fromhex('5260205ff3')

if __name__=='__main__':
    assert 64*6144**2 < 2**32
    for name,seq,n in [('double-cycle',kernel(),2),('fused-cycle',fused(),1),('stride-cycle',stride(),1)]:
        check(model(generate(name,seq,n)), True)
