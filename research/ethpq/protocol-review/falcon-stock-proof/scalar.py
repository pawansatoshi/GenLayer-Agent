"""Independent scalar norm schedules for stock proof experiments."""
from pathlib import Path
import json
Q = 12289
U = 2 ** 256 - 1
R = U // 65535
TARGET = 'ethfalcon-normalize512-evm'
compiler = dict(language='Yul', optimize=False, optimize_runs=200, via_ir=False)

def certificate():
    for t in range(1 - Q, Q):
        r = t % Q
        assert min(r, Q - r) ** 2 == ((t + Q + 6144) % Q - 6144) ** 2
    for b in range(65536):
        assert (b > 12288) == (b >= Q)
        assert (b - (b > 6144) * Q) ** 2 == (Q - b if b > 6144 else b) ** 2

def build(count, exact=False, packed=False):
    out = bytearray()

    def op(*args):
        out.extend(args)

    def push(v):
        k = (v.bit_length() + 7) // 8
        op(95 + k, *v.to_bytes(k, 'big'))

    def dup(i):
        assert 1 <= i <= 16, i
        op(127 + i)

    def swap(i):
        op(143 + i)

    def load(offset, depth):
        dup(depth)
        if offset:
            push(offset)
            op(1)
        op(53)

    def lane(offset, extra):
        push(offset if offset % 64 == 2 else offset + 30)
        op(81)
        if offset % 64 != 2:
            dup(9 + extra)
            op(28)

    def square(extra):
        dup(8 + extra)
        dup(2)
        op(17)
        dup(8 + extra)
        op(2, 1, 128, 2)
    # Frame from top: total, pointer, range, bad, q, -q, half, shift, max, msb, bias, offset, -half, destination.
    op(88, 97, 0, 0, 1)
    for c in (U + 1 - 6144, 18433, 20479 * R, 32768 * R, 12288, 240, 6144, U + 1 - Q, Q, 0, 0, 4, 0):
        push(c)
    dest = len(out)
    out[2:4] = dest.to_bytes(2, 'big')
    op(91)
    swap(2)
    for off, mem in ((0, 32), (2048, 96)):
        load(off, 2)
        dup(1)
        push(mem)
        op(82)
        dup(1)
        if exact:
            dup(12)
            op(25, 22)
        dup(13)
        op(1, 23, 23)
    swap(2)
    for i in range(16):
        dup(5)
        lane(2 + 2 * i, 1)
        dup(14 if i < count else 7)
        op(3)
        lane(66 + 2 * i, 2)
        op(8)
        if i < count:
            dup(14)
            op(1, 128, 2)
        else:
            square(0)
        op(1)
    if packed:
        swap(3)
        load(1024, 2)
        dup(1)
        push(160)
        op(82)
        dup(1)
        if exact:
            dup(12)
            op(25, 22)
        dup(13)
        op(1, 23, 23)
        swap(3)
        for i in range(16):
            lane(130 + 2 * i, 0)
            square(0)
            op(1)
    else:
        load(1024, 2)
        push(160)
        op(82)
        for start, n in [(0, 6), (6, 5), (11, 5)]:
            for j in range(n):
                lane(130 + 2 * (start + j), j)
            swap(n + 3)
            for d in [n + 4] + list(range(2, n + 1)):
                dup(9 + n)
                dup(d + 1)
                op(17, 23)
            swap(n + 3)
            for j in range(n):
                square(n - 1)
                if j < n - 1:
                    swap(n - 1 - j)
            op(*[1] * n)
    swap(1)
    push(32)
    op(1)
    swap(1)
    push(1028)
    dup(3)
    op(16)
    dup(15)
    op(87)
    return out.hex()

def artifact(count, exact=False, packed=False):
    block = build(count, exact, packed)
    src = f'// SPDX-License-Identifier: MIT\n// ZKNoxHQ/ETHFALCON 5d60fa17. Scalar generator in scalar.py.\nobject "Scalar" {{ code {{\n    if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) {{ revert(0,0) }}\n    let dst, negHalf, offset, bias, msb, maximum, shift, half, negQ, q, bad, invalidRange, ptr, total := verbatim_0i_14o(hex"{block}")\n    if and(invalidRange,msb) {{ revert(0,0) }}\n    mstore(0,iszero(or(bad,gt(total,34034726))))\n    return(0,32)\n}} }}\n'
    if packed:
        src = src.replace('or(bad,gt', 'or(and(bad,msb),gt')
    from ratchet import evm_miter as V
    code = V.compile_source(src, compiler)
    return dict(format='evm-equivalence-v1', target=TARGET, bytecode='0x' + code.hex(), source=src, compiler=compiler)
if __name__ == '__main__':
    certificate()
    for tag in ('0x', '3', '4x', 'p0x', 'p0'):
        a = json.loads(Path(__file__).with_name(tag + '.json').read_bytes())
        block = build(int(tag.strip('px')), tag.endswith('x'), tag.startswith('p'))
        assert 'hex"' + block + '"' in a['source']
        assert block in a['bytecode']
        print(tag, 'loop matched')
