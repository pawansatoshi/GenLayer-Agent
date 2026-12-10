"""Generate and certify carry-free paired GF(2^64) kernels from a bounded design space."""

import random
from collections import Counter
from time import perf_counter_ns

LANES = (*range(64), *range(128, 192))
EXPECTED = {(left, right, left + right) for left in range(64) for right in LANES}
# The earlier top-four correction is the control. The other layouts are local hypotheses.
DESIGNS = {
    "r4-bottom": (4, frozenset(range(4))),
    "r4-middle": (4, frozenset(range(28, 32))),
    "r5": (5, frozenset()),
    "r6": (6, frozenset()),
    "r7": (7, frozenset()),
}
CONTROL = (4, frozenset(range(60, 64)))
WORD_MASK = (1 << 256) - 1


def mask(bits):
    return sum(1 << bit for bit in bits)


def schedule(width, correction):
    """Group word products by the position of their parity bit."""
    left = [set(range(index, 64, width)) - correction for index in range(width)]
    right = [{bit for bit in LANES if bit % width == index} for index in range(width)]
    terms = [[] for _ in range(width)]
    for a, first in enumerate(left):
        for b, second in enumerate(right):
            terms[(a + b) % width].append((first, second))
    return terms


def certify(width, correction, terms):
    projection = set()
    maximum = 0
    for residue, group in enumerate(terms):
        for first, second in group:
            if not first <= set(range(64)) or not second <= set(LANES):
                raise ValueError("Word operand exceeds the supported layout")
            product = {(a, b, a + b) for a in first for b in second}
            coefficients = Counter(degree for _, _, degree in product)
            bound = max(coefficients.values(), default=0)
            if bound >= 1 << width or any(degree >= 256 or degree % width != residue for degree in coefficients):
                raise ValueError("A product can carry into a selected parity bit")
            maximum = max(maximum, bound)
            projection ^= product
    projection ^= {(a, b, a + b) for a in correction for b in LANES}
    if projection != EXPECTED:
        raise ValueError("The generated polynomial differs from the reference")
    return maximum, len(projection)


def xor(expressions):
    if len(expressions) == 1:
        return expressions[0]
    midpoint = len(expressions) // 2
    return f"xor({xor(expressions[:midpoint])}, {xor(expressions[midpoint:])})"


def kernel_source(width, correction, terms):
    lines = ["function pcl(a, B) -> acc {", "    let b := shr(64, B)"]
    names = {}
    for group in terms:
        for left, right in group:
            for operand, selected in (("a", left), ("b", right)):
                key = operand, mask(selected)
                if key not in names:
                    names[key] = f"{operand}{len(names)}"
                    lines.append(f"    let {names[key]} := and({operand}, {key[1]:#x})")
    for residue, group in enumerate(terms):
        products = [f"mul({names['a', mask(left)]}, {names['b', mask(right)]})" for left, right in group]
        parity = mask(range(residue, 256, width))
        expression = f"and({xor(products)}, {parity:#x})"
        lines.append(f"    acc := {f'xor(acc, {expression})' if residue else expression}")
    for bit in sorted(correction):
        lines.append(f"    acc := xor(acc, and(shl({bit}, b), sub(0, and(shr({bit}, a), 1))))")
    return "\n".join([*lines, "}"])


def executable(width, correction, terms):
    groups = [(mask(range(i, 256, width)), [(mask(a), mask(b)) for a, b in group])
              for i, group in enumerate(terms)]

    def evaluate(a, b):
        result = 0
        for parity, group in groups:
            for left, right in group:
                result ^= (a & left) * (b & right) & parity
        for bit in correction:
            result ^= (b << bit) & WORD_MASK if (a >> bit) & 1 else 0
        return result

    return evaluate


def reference(a, b):
    result = 0
    for bit in range(64):
        if (a >> bit) & 1:
            result ^= b << bit
    return result


def experiment(design):
    width, correction = DESIGNS[design]
    terms = schedule(width, correction)
    maximum, monomials = certify(width, correction, terms)
    candidate = executable(width, correction, terms)
    baseline = executable(*CONTROL, schedule(*CONTROL))
    vectors = [(a, b | (c << 128)) for a in (0, 1, 2**64-1) for b in (0, 1, 2**64-1) for c in (0, 1, 2**64-1)]
    # Seeded differential test vectors are reproducible and never used for security decisions.
    rng = random.Random(698)  # nosec B311
    vectors.extend((rng.getrandbits(64), rng.getrandbits(64) | (rng.getrandbits(64) << 128)) for _ in range(256))
    expected = [reference(*vector) for vector in vectors]
    timings = []
    for evaluate in (baseline, candidate):
        start = perf_counter_ns()
        actual = [evaluate(*vector) for vector in vectors]
        timings.append(perf_counter_ns() - start)
        if actual != expected:
            raise ValueError("The executable kernel disagrees with independent differential tests")
    return {
        "design": design, "monomials": monomials, "largest_coefficient": maximum,
        "radix": 1 << width, "vectors": len(vectors), "integer_products": width * width,
        "control_kernel_python_ns": timings[0], "candidate_kernel_python_ns": timings[1],
        "scope": "source_kernel", "official_evm_equivalence": False,
    }, kernel_source(width, correction, terms)
