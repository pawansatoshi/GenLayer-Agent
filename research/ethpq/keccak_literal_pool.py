"""Reduce the code-size cost of repeated wide literals in staged Keccak.

The input is the immutable PR 241 artifact. We add a constant prefix below
the original stack, preserve the relative indices of its existing operands,
and relocate its cuts. The official checker independently re-proves every
cut and all 24 rounds for the resulting artifact.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


BASELINE_SHA256 = "045e8694c1a751a8018a857bcfc829be981881fa5a2dc1a560ed1ca6f9066009"
TARGET = "keccak-f1600-24r-evm"

# The baseline is straight-line code. Refuse opcodes outside this audited set,
# in particular jumps and instructions whose value depends on the new code.
EFFECT = {
    0x01: -1, 0x02: -1, 0x16: -1, 0x17: -1, 0x18: -1, 0x19: 0,
    0x1B: -1, 0x1C: -1, 0x35: 0, 0x36: 1, 0x51: 0, 0x52: -2,
    0x58: 1, 0x59: 1, 0xF3: -2,
}


def instructions(code):
    """Yield old offset, instruction bytes and old relative stack height."""
    pc = height = 0
    while pc < len(code):
        op = code[pc]
        end = pc + 1
        if 0x5F <= op <= 0x7F:
            end += op - 0x5F
            delta = 1
        elif 0x80 <= op <= 0x8F:
            if height < op - 0x7F:
                raise ValueError("Original DUP is outside the stack")
            delta = 1
        elif 0x90 <= op <= 0x9F:
            if height <= op - 0x8F:
                raise ValueError("Original SWAP is outside the stack")
            delta = 0
        else:
            if op not in EFFECT:
                raise ValueError(f"Unexpected opcode 0x{op:02x} at {pc}")
            if op == 0xF3 and end != len(code):
                raise ValueError("Return must terminate the straight-line program")
            delta = EFFECT[op]
        if end > len(code) or height + delta < 0:
            raise ValueError("Invalid baseline stack or instruction length")
        yield pc, code[pc:end], height
        pc, height = end, height + delta


def select_pool(rows, maximum=5):
    # Highest stack slot has the smallest incoming DUP depth. Account for
    # the bytes added by the prefix before accepting each candidate literal.
    savings = [Counter() for _ in range(maximum)]
    for _, raw, height in rows:
        if 0x60 <= raw[0] <= 0x7F:
            for depth in range(min(maximum, max(0, 16 - height))):
                savings[depth][raw] += len(raw) - 1
    pool = []
    for counts in savings:
        options = [(count - len(raw), raw) for raw, count in counts.items() if raw not in pool]
        net, literal = max(options, default=(0, b""))
        if net <= 0:
            break
        pool.append(literal)
    return pool


def compact(code, cuts):
    rows = list(instructions(code))
    top_to_bottom = select_pool(rows)
    pool = {raw: depth for depth, raw in enumerate(top_to_bottom, 1)}
    prefix = top_to_bottom[::-1]
    out = bytearray(b"".join(prefix))
    relocation = {}
    reused = pc_expansions = 0
    for pc, raw, height in rows:
        relocation[pc] = len(out)
        depth = pool.get(raw, 17) + height
        if depth <= 16:
            # DUP and the original PUSHn both cost 3 Prague gas.
            out.append(0x7F + depth)
            reused += 1
        elif raw == b"\x58" and pc != len(out):
            # PC-as-constant must retain the old value when the code moves.
            width = max(1, (pc.bit_length() + 7) // 8)
            out.extend(bytes((0x5F + width,)) + pc.to_bytes(width, "big"))
            pc_expansions += 1
        else:
            out.extend(raw)
    constants = [{"const": hex(int.from_bytes(raw[1:], "big"))} for raw in prefix]
    relocated_cuts = [
        {**cut, "pc": relocation[cut["pc"]], "stack": constants + cut["stack"]}
        for cut in cuts
    ]
    return bytes(out), relocated_cuts, {"prefix_pushes": len(prefix), "dups": reused, "pc_expansions": pc_expansions}


def candidate(artifact):
    code = bytes.fromhex(artifact["bytecode"].removeprefix("0x"))
    rebuilt, cuts, metrics = compact(code, artifact["cuts"])
    # The candidate source contains the audited upstream generator and this
    # pure transformation. `run` below produces the exact artifact bytes.
    marker = "if __name__ == '__main__':"
    source, previous = artifact["source"].rsplit(marker, 1)
    if not previous.strip().startswith("code, _ = generate()"):
        raise ValueError("Unexpected upstream generator entry point")
    transform = Path(__file__).read_text(encoding="utf-8").split("def candidate(artifact):", 1)[0]
    transform = transform[transform.index("EFFECT = "):]
    source += "\nfrom collections import Counter\n\n" + transform + "\n" + marker + "\n    code, cuts = generate()\n"
    source += "    code, _, _ = compact(code, cuts)\n    print('0x' + code.hex())\n"
    return {**artifact, "cuts": cuts, "bytecode": "0x" + rebuilt.hex(), "source": source}, {
        "baseline_bytes": len(code), "candidate_bytes": len(rebuilt), **metrics,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raw = args.baseline.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BASELINE_SHA256:
        raise SystemExit("Input does not match the pinned PR 241 artifact")
    artifact = json.loads(raw)
    if artifact["target"] != TARGET:
        raise SystemExit("Unexpected Keccak target")
    result, metrics = candidate(artifact)
    args.output.write_text(json.dumps(result) + "\n", encoding="utf-8")
    print(json.dumps(metrics, sort_keys=True))


if __name__ == "__main__":
    main()
