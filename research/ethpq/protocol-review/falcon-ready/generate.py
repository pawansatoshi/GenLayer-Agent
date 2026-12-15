"""Reproduce the scalar control, packed difference and split-return experiments."""
from pathlib import Path
import json
import sys

here = Path(__file__).resolve().parent
base = here.parent / 'falcon-stock-proof'
sys.path.insert(0, str(base))
import scalar
from ratchet import evm_miter as V


def validate():
    scalar.certificate()
    q = scalar.Q
    for x in range(1 << 16):
        biased = (x & 32767) + 20479
        assert bool((x | biased) & 32768) == (x >= q)
        isolated = q + 32768 - (x & 32767)
        assert 12290 <= isolated <= 45057
        if x < q:
            assert (isolated & 32767) == q - x
    for stride in (1, 3, 5, 7, 9, 11, 13, 15):
        for t in range(q):
            digits = [(t + stride*i) % q for i in range(16)]
            w = sum(x << (16*i) for i,x in enumerate(digits))
            expected = sum((q-x) << (16*i) for i,x in enumerate(digits))
            assert q*scalar.R - w == expected


def generate(tag):
    exact = tag.endswith('x')
    split = tag.startswith('sp')
    a = scalar.artifact(0, exact, split)
    src = a['source']
    if split:
        src = src.replace('mstore(0,iszero(or(and(bad,msb),gt(total,34034726))))',
                          'if and(bad,msb) { mstore(0,0) return(0,32) }\n    mstore(0,iszero(gt(total,34034726)))')
    elif tag != '0':
        # Convert the unused offset constant to a lane broadcast. Subtract
        # on the stored copy, retaining the raw word for range validation.
        iso = tag.startswith('iso')
        c = (scalar.Q + (32768 if iso else 0))*scalar.R
        loop = bytearray.fromhex(scalar.build(0, exact))
        dest = int.from_bytes(loop[2:4],'big')
        assert loop[38:41] == bytes.fromhex('614801')
        loop[38:41] = bytes([127]) + c.to_bytes(32,'big')
        loop[2:4] = (dest+30).to_bytes(2,'big')
        # Insert before PUSH1 32 MSTORE. DUP12 NOT AND selects low 15 bits.
        pos = loop.index(bytes.fromhex('602052'),dest+30)
        mask = bytes.fromhex('8b1916') if iso else b''
        loop[pos:pos] = mask + bytes.fromhex('8d03') + mask
        # Only remove DUP7 SUB in the s1 lane sequence.
        start = dest+31
        end = loop.index(bytes.fromhex('816104000135'),start)
        body = loop[start:end]
        assert body.count(bytes.fromhex('8603')) == 16
        loop[start:end] = body.replace(bytes.fromhex('8603'),b'')
        src = src.replace(scalar.build(0,exact),loop.hex())
    a['source'] = src
    a['bytecode'] = '0x' + V.compile_source(src,a['compiler']).hex()
    return a


if __name__ == '__main__':
    validate()
    for tag in ('0','subx','sub','isox','iso','sp0x','sp0'):
        payload = json.dumps(generate(tag),indent=2)+'\n'
        path = here/(tag+'.json')
        if path.exists():
            assert payload == path.read_text(), tag
        else:
            path.write_text(payload)
        print(tag, 'OK')
