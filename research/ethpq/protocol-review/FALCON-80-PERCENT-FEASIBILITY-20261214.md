# Falcon independent 80% gas-reduction feasibility study — 14 December 2026

## Objective and baseline

Reduce the measured 34,658-gas research runtime by at least 80%, to **6,931 gas or less** (execution gas, same measurement convention). The 47,650-gas original submission would require 9,530 gas or less for an 80% reduction; use the stricter research baseline. No such result has yet been demonstrated. Keep the exact reference behavior, inclusive norm threshold, canonical checks, ABI and revert outcomes; no checker or proof weakening.

Baseline: [diagonals.yul](../audit/diagonals.yul), [existing recorded measurement](../audit/evidence/diagonals.json), runtime SHA-256 b7a4c50d224a30eeef5d3a55336e3acb2f65efca65f0594fcdacaa96bb3090d0.

## Independent feasibility experiment: current sparse-square geometry

Executed an exhaustive enumeration of every normalized nonempty lane group starting at lane 0 with offsets 0..7 (128 masks). Require each 26-bit square window at offset 32*x to lie in the 256-bit word, no other product at that window or above its first bit and below its last bit, and the sum of maximal lower terms to be strictly less than 2^(32*x). All ordered products are counted before any projection. Each coefficient magnitude is at most 6144. Then solved the exact minimum partition of the 16 lanes using all translated valid groups and memoized subset recursion.

Results: 11 valid normalized groups (1 singleton, 6 pairs, 4 triples), no groups of four or more; minimum partition six groups; 566 memoized nonempty partition states in this enumeration. Example partition: [0,2], [1,3], [4,6,10], [5,7,11], [8,12,14], [9,13,15]. The existing candidate also has six groups. This result is limited to this nonnegative direct-square geometry; it does not imply a general lower bound for Falcon.

Reproduction (Python standard library only):

```python
from functools import lru_cache

H = 6144
valid = []
for mask in range(1, 256, 2):
    group = tuple(i for i in range(8) if mask & (1 << i))
    ok = True
    for x in group:
        k = 32*x
        lower = 0
        for a in group:
            for b in group:
                if a == b == x:
                    continue
                p = 16*(a+b)
                if p < k:
                    lower += H*H << p
                elif p < k+26:
                    ok = False
        if k+26 > 256 or lower >= (1 << k):
            ok = False
    if ok:
        valid.append(group)

options = [[] for _ in range(16)]
for start in range(16):
    for g in valid:
        a = tuple(start+x for x in g)
        if a[-1] < 16:
            options[start].append((a, sum(1 << x for x in a)))

@lru_cache(None)
def best(mask):
    if not mask:
        return ()
    first = (mask & -mask).bit_length()-1
    candidates = ((a,) + best(mask ^ bits)
                  for a, bits in options[first] if mask & bits == bits)
    return min(candidates, key=len)

assert [sum(len(g)==n for g in valid) for n in range(1,9)] == [1,6,4,0,0,0,0,0]
assert len(best(65535)) == 6
print(len(valid), best(65535))
```

## Performance engineering gates

The current source loops 32 times and calls its six-group square routine twice per iteration. Source inspection implies 12 square products per iteration, two magnitude products, one modular correction product and one horizontal-sum product; source-level counts are not a compiled opcode trace. Changing only the existing partition cannot meet the target. Before implementing a new original architecture, profile the compiled runtime under the unchanged concrete interpreter and cross-check execution gas with the standard EVM engine. Account for stack movement, branching, masking, memory and arithmetic rather than assuming bytecode size is proportional to execution gas. Compare hypotheses to the existing exact baseline and reject ones that do not preserve the reference semantics.

Stage gates: measure actual results below 30,000, 20,000, 10,000, then 6,931 gas; these are targets, not measured improvements. Prefer independent mathematical representation research over copying any competing implementation. For each candidate require exact artifact identity, pinned reference regression, existing differential and boundary checks, independent arithmetic review, unchanged guard/return behavior, stock gas witness, and normal official equivalence verification. No claim, upstream submission, or hosted rerun is authorized by this study. Keep the official submission and existing research artifacts unchanged.

**Outcome:** feasibility experiment complete; new reduced-gas runtime not yet produced. No official acceptance or reward inferred.
