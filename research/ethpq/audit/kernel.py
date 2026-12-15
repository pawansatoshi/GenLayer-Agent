"""Independent, sufficient rule for two parallel polynomial products.

A homogeneous form on A (64 bits), B (128 bits), or A x B is completely
determined by its evaluation on pairs of basis vectors. A Python int holds
all 8192 evaluations of ONE output bit. Never infer linearity by sampling.
"""
from collections import Counter
from dataclasses import dataclass

from ratchet import evm_disasm as dis

U64 = (1 << 64) - 1
LANES = U64 | (U64 << 128)
PARITY = sum(1 << i for i in range(0, 256, 4))
RETURN = object()  # Never a numeric value or polynomial input.


class Unsupported(ValueError):
    pass


def need(ok, message):
    if not ok:
        raise Unsupported(message)


@dataclass(frozen=True)
class Form:
    kind: str
    bits: dict
    projected_only: bool = False

    def exact(self):
        need(not self.projected_only, "unprojected integer carry")
        return self

    def shift(self, n):
        return Form(self.kind, {k+n: v for k, v in self.exact().bits.items()
                                if 0 <= k+n < 256})

    def mask(self, m):
        need(type(m) is int, "mask must be literal")
        need(not self.projected_only or not m & ~PARITY, "unsafe projection")
        return Form(self.kind, {k: v for k, v in self.bits.items() if m >> k & 1})

    def sign_mask(self):
        # SAR(255,x) repeats one sign bit. No other arithmetic shifts allowed.
        sign = self.exact().bits.get(255, 0)
        return Form(self.kind, {i: sign for i in range(256)} if sign else {})

    def bit_and(self, other):
        need({self.kind, other.kind} == {"a", "b"}, "AND mixes degrees")
        a, b = self.exact().bits, other.exact().bits
        return Form("ab", {i: v for i in a.keys() & b.keys() if (v := a[i] & b[i])})

    def combine(self, other, is_or):
        need(self.kind == other.kind, "mixed degrees")
        a, b = self.exact().bits, other.exact().bits
        need(not is_or or a.keys().isdisjoint(b), "overlapping OR")
        return Form(self.kind, {k: v for k in a.keys() | b.keys()
                                if (v := a.get(k, 0) ^ b.get(k, 0))})

    def product(self, other):
        need({self.kind, other.kind} == {"a", "b"}, "non-bilinear product")
        a, b = self.exact().bits, other.exact().bits
        # Bound the INTEGER digit by the number of contributing bit pairs,
        # before cancelling anything over GF(2). Terms above bit 255 vanish.
        count = Counter(i+j for i in a for j in b if i+j < 256)
        peak = max(count.values(), default=0)
        need(peak <= 1 or (peak < 16 and all(k % 4 == 0 for k in count)),
             "unproved carry bound")
        bits = {}
        for i, x in a.items():
            for j, y in b.items():
                if i+j < 256:
                    bits[i+j] = bits.get(i+j, 0) ^ (x & y)
        return Form("ab", {k: v for k, v in bits.items() if v}, peak > 1), peak


def basis():
    # Evaluation (i,j) occupies bit 128*i+j. B's two limbs start at 64,192.
    a = Form("a", {i: ((1 << 128)-1) << (128*i) for i in range(64)})
    col = sum(1 << (128*i) for i in range(64))
    b = Form("b", {64 + j % 64 + 128*(j//64): col << j for j in range(128)})
    expected = {}
    for i in range(64):
        for j in range(128):
            k = i + j % 64 + 128*(j//64)
            expected[k] = expected.get(k, 0) | (1 << (128*i+j))
    return a, b, Form("ab", expected)


def evaluate(ins):
    """Check a complete block on an isolated [return, B, a] frame."""
    a, b, expected = basis()
    st = [RETURN, b, a]
    peak = len(st)
    products = []
    need(ins and ins[0][1] == 0x5b and ins[-1][1] == 0x56, "block boundary")
    for pc, op, imm in ins[1:-1]:
        if 0x5f <= op <= 0x7f:
            st.append(imm)
        elif 0x80 <= op <= 0x8f:
            n = op - 0x7f
            need(len(st) >= n, "read below frame")
            st.append(st[-n])
        elif 0x90 <= op <= 0x9f:
            n = op - 0x8f
            need(len(st) > n, "swap below frame")
            st[-1], st[-1-n] = st[-1-n], st[-1]
        elif op == 0x50:
            need(st, "pop below frame")
            st.pop()
        else:
            need(op in (2, 0x16, 0x17, 0x18, 0x1b, 0x1c, 0x1d), "unsupported instruction")
            need(len(st) >= 2, "operation below frame")
            x, y = st.pop(), st.pop()
            need(x is not RETURN and y is not RETURN, "return address used as data")
            if op in (0x1b, 0x1c):
                need(type(x) is int and isinstance(y, Form), "unsupported shift")
                v = y.shift(x if op == 0x1b else -x)
            elif op == 0x1d:
                need(type(x) is int and x == 255 and isinstance(y, Form), "unsupported SAR")
                v = y.sign_mask()
            elif op == 0x16 and isinstance(x, Form) and isinstance(y, Form):
                v = x.bit_and(y)
            elif op == 0x18 and type(y) is int and y == 0 and isinstance(x, Form):
                v = x.exact()
            elif op == 0x16:
                if type(y) is int:
                    x, y = y, x
                need(isinstance(y, Form), "unsupported AND")
                v = y.mask(x)
            else:
                need(isinstance(x, Form) and isinstance(y, Form), "unsupported operand")
                if op == 2:
                    v, bound = x.product(y)
                    products.append((pc, bound))
                else:
                    v = x.combine(y, op == 0x17)
            st.append(v)
        peak = max(peak, len(st))
    need(len(st) == 2 and st[-1] is RETURN, "wrong continuation or return stack")
    need(st[0] == expected, "incorrect bilinear map")
    return peak, products


def certify(code):
    # Only the final straight-line block is eligible. Unsupported shapes fail.
    ins, dests = dis.disassemble(code)
    need(dests, "missing kernel")
    entry = max(dests)
    block = [row for row in ins if row[0] >= entry]
    need(len(block) <= 768, "kernel instruction budget")
    peak, products = evaluate(block)
    return entry, block, peak, products
