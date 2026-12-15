"""Observe concrete interpreter instruction counts without changing execution.

Research-only diagnostic. The interpreter, opcode rules, gas accounting and
acceptance path remain unchanged. Trace only the concrete execution of a
fixed public regression input; do not use this diagnostic as proof.
"""
from collections import Counter
import inspect
import sys
from ratchet import symbolic_evm as S

def category(op):
    if op == 0x5f or 0x60 <= op <= 0x9f or op == 0x50:
        return "stack"
    if op in (0x56, 0x57, 0x5b):
        return "control"
    if op in (0x35, 0x36, 0x37):
        return "calldata"
    if op in (0x51, 0x52, 0x53):
        return "memory"
    if op in (0x02, 0x08, 0x09):
        return "multiplication_modular"
    if 0x01 <= op <= 0x1d:
        return "other_arithmetic_logic"
    return "other"

def profile(code, data, limits, anvil):
    lines, first = inspect.getsourcelines(S.Machine.step_until_halt)
    matches = [first+i for i, line in enumerate(lines)
               if line.strip() == "st.gas += STATIC_GAS.get(op, 0)"]
    if len(matches) != 1:
        raise RuntimeError("Pinned observation line changed")
    target = S.Machine.step_until_halt.__code__
    count = Counter()
    def observe(frame, event, arg):
        if frame.f_code is target:
            if event == "line" and frame.f_lineno == matches[0]:
                count[frame.f_locals["op"]] += 1
            return observe
        return None
    plain = S.run_concrete(code, data, limits)
    if not plain[0]:
        raise RuntimeError("Expected successful public profiling vector")
    if sys.gettrace() is not None:
        raise RuntimeError("Unexpected preexisting trace")
    sys.settrace(observe)
    try:
        traced = S.run_concrete(code, data, limits)
    finally:
        sys.settrace(None)
    if traced != plain or anvil.measure(code, data) != plain[:3]:
        raise RuntimeError("Observation cross-check failed")
    by_category = Counter()
    for op, n in count.items():
        by_category[category(op)] += S.STATIC_GAS.get(op, 0)*n
    static_total = sum(by_category.values())
    if not count or not 0 < static_total <= plain[2]:
        raise RuntimeError("Gas accounting inconsistent")
    return dict(execution_gas=plain[2], instructions=sum(count.values()),
                static_gas=static_total, remaining_dynamic_gas=plain[2]-static_total,
                categories=dict(by_category),
                opcodes=[dict(opcode=f"0x{op:02x}", count=n,
                              static_gas=n*S.STATIC_GAS.get(op, 0))
                         for op,n in sorted(count.items())],
                scope="single concrete input; not equivalence or general lower bound")
