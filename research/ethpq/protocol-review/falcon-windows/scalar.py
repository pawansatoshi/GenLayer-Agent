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

def build():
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

    def pc():
        # Pinned unoptimized ABI prefix, checked against compiled code.
        return 28 + len(out)

    def lane(offset, extra):
        group, j = divmod(offset - 2, 64)
        addr = positions[group] + (j if j else -30)
        if pc() == addr:
            op(88)
        else:
            push(addr)
        op(81)
        if j:
            if pc() == 240:
                op(88)
            else:
                dup(9 + extra)
            op(28)

    def square(extra, literal=False):
        op(89, 129, 17)
        if literal:
            push(U + 1 - Q)
        else:
            dup(6 + extra)
        op(2, 1, 128, 2)
    # Frame from top: sum, high limit, bad s2, -q, pointer, bad input, q, shift, q-1, mask, bias, destination.
    positions = []
    push(0)
    # Make MSIZE exactly 6144 before the first comparison.
    push(6112)
    op(82)
    op(96, 0)
    for c in (20479 * R, 32768 * R, 12288, 240, Q, 0, 4, U + 1 - Q, 0, (Q << 240) - 1, 0):
        if c == U + 1 - Q:
            push(Q - 1)
            op(25)
        elif c == 4:
            op(107, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4)
        elif c == (Q << 240) - 1:
            push(53247)
            push(240)
            op(27, 25)
        else:
            push(c)
    dest = len(out)
    out[6] = dest + 28
    op(91)
    swap(5)
    for off in (0, 2048):
        load(off, 5)
        dup(1)
        if off == 0:
            positions.append(pc())
            op(88)
        else:
            positions.append(30)
            op(98, 0, 0, 30)
        op(82, 128)
        dup(13)
        op(1, 23, 23)
    swap(5)
    for i in [13] + [i for i in range(16) if i != 13]:
        dup(7)
        lane(2 + 2 * i, 1)
        dup(9)
        op(3)
        lane(66 + 2 * i, 2)
        op(8)
        square(0)
        op(1)
    load(1024, 5)
    positions.append(pc())
    op(88, 82)
    # PC advances by two per PC/MLOAD pair. The high 16 bits are the lane.
    n = 13
    for j in range(n):
        assert pc() == positions[2] + 2 * j + 2
        op(88, 81)
    swap(n + 2)
    for d in [n + 3] + list(range(2, n + 1)):
        dup(d)
        dup(n + 3)
        op(16, 23)
    swap(n + 2)
    for j in range(n):
        push(240)
        op(28)
        square(n - 1 if j == 0 else n - j, j < 3)
        if j:
            op(1)
        if j < n - 1:
            swap(1)
    op(1)
    # Remaining lanes use exact scalar comparisons.
    n = 3
    for j, i in enumerate([0, 14, 15]):
        lane(130 + 2 * i, j)
    swap(n + 2)
    for d in [n + 3, 2, 3]:
        dup(9 + n)
        dup(d + 1)
        op(17, 23)
    swap(n + 2)
    for j in range(n):
        square(n - 1)
        if j < n - 1:
            swap(n - 1 - j)
    op(1, 1, 1)
    swap(4)
    push(32)
    op(1)
    swap(4)
    push(1028)
    dup(6)
    op(16)
    dup(13)
    op(87)
    return out.hex()

def artifact():
    block = build()
    src = f'// SPDX-License-Identifier: MIT\n// ZKNoxHQ/ETHFALCON 5d60fa17. Scalar generator in scalar.py.\nobject "Scalar" {{ code {{\n    if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) {{ revert(0,0) }}\n    let dst, bias, msb, maximum, shift, q, invalidRange, ptr, negQ, bad, highlimit, total := verbatim_0i_12o(hex"{block}")\n    if and(invalidRange,msb) {{ revert(0,0) }}\n    mstore(0,iszero(or(bad,gt(total,34034726))))\n    return(0,32)\n}} }}\n'
    from ratchet import evm_miter as V
    code = V.compile_source(src, compiler)
    return dict(format='evm-equivalence-v1', target=TARGET, bytecode='0x' + code.hex(), source=src, compiler=compiler)
if __name__ == '__main__':
    certificate()
    for x in range(65536):
        for tail in (0, (1 << 240)-1):
            assert ((x << 240) + tail > (Q << 240)-1) == (x >= Q)
    a = artifact()
    assert a == json.loads(Path(__file__).with_name("pass1.json").read_text())
    assert a["bytecode"][2+28*2:].startswith(build())
    print("Exhaustive threshold endpoints and compiled artifact match")
