# Reusing Falcon range checks for modular reduction

## Two implementations

[Compact Frame](falcon-80/compact-frame.yul) holds eight repeated constants instead of the nine in [Stacked Moduli](FALCON-DEFERRED-SQUARE-20261214.md). Inlining a constant twice costs immediate bytes but removes one setup instruction and one terminal output. All arithmetic stays fixed. The [generator](falcon-80/complement_pair.py) selects a minimum-length feasible cache for that count.

[Complement Pair](falcon-80/complement-pair.yul) uses different range tests for h and s. Let R repeat 1 in each 16-bit lane. Compute H = h + 20479 R and S = 12288 R − s. OR the raw and transformed words into the h/s failure flags. A raw high bit always survives. With all raw high bits clear, H cannot carry and its high bits mark h ≥ 12289. For S, the least significant noncanonical s lane sees no incoming borrow and underflows by at most 20,479, setting its high bit. Subsequent borrows cannot undo that flag. With canonical s there is no borrow.

For canonical inputs H + S has lanes z = 32767 + t, with t = h − s in [−12288,12288]. The range [20479,45055] fits without carry. Bit 15 now detects t > 0 for free. Subtract 12289 times that indicator and subtract 18431. This gives a in [2048,14336]. In particular t = 0 maps to 14336, representing residue 12289 with offset 2047. The existing reflection, XOR with 16383 when bit 13 is set and then subtract 2047, maps this endpoint to zero. It gives min(t mod q, (−t) mod q) throughout. The aggregate word subtraction via a negative multiplier is exact modulo 2²⁵⁶ because the unwrapped final digits are nonnegative and fit.

The first transformed s word temporarily occupies the previous range flag position. The updated flag moves back after the fourth load, leaving both pairs adjacent. This avoids two extra frame exchanges. The b check, final inclusive decision, ABI and precedence of h/s failure remain unchanged. The previous two 64-bit subtotal bounds still apply. The new loop body costs 863 gas per pair, down from 866.

## What can ideal stack scheduling achieve?

Consider a valid path starting with an empty EVM stack. Assign each instruction the weight w = static gas − 2 × change in stack height. A push or duplicate costs at least two gas, so all weights are nonnegative for the instruction family here. They sum to static gas minus twice the final stack height. Dynamic costs are nonnegative. Therefore **any subset of the instruction weights gives a lower bound**, even with free swaps, ideal constant placement and all uncounted work costed at zero.

This table covers implementations retaining the following disjoint operations. Binary arithmetic, shifts, AND, XOR and OR weigh 5 each, MUL weighs 7, MULMOD weighs 12 and CALLDATALOAD weighs 3.

| Required work in this model | Weight |
|---|---:|
| 256 explicit masks and cyclic squares, 255 binary merges | 5,627 |
| 96 loads, 96 bias operations, 190 ORs to reduce 192 raw and transformed words to two flags | 1,718 |
| 64 magnitude reflections, each with shift, mask, multiply, XOR and offset | 1,728 |
| 32 reductions, each with a pair operation, shift, mask, multiply, correction and offset | 1,024 |
| **Restricted subtotal** | **10,097** |

The pair operation is H + S in Complement Pair. The two offsets in this accounting occur at different stages, one before reflection and one after. The new shared range transforms are counted only in the guard row. All pointer arithmetic, ABI checks, control flow, final reduction and alignment work are omitted. This subtotal is 98 gas over 9,999. It rules out a scheduling-only solution for this template. It does not establish a universal lower bound or rule out different magnitude encodings, validation algorithms or square representations.

## Reproduction

Run python3 falcon-80/complement_pair.py for both sources, 65,536 lane values per guard, 24,577 canonical differences and 262 synthetic norm cases per candidate. Run python3 check_complement_result.py to verify archived identities, replay 262 norm and three ABI cases plus 768 additional boundary checks per runtime, and reconcile opcode weights on the public all-zero vector. The trace checks operation counts and the stack accounting identity on that path. Selection requires the separate pinned stock gas witness.

## Decision

[Benchmark](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49337935936/job/151825014051) · [Source commit](https://github.com/pawansatoshi/GenLayer-Agent/commit/6fd60426015dbd356acab4b8be29551aa3fd545d) · [Ledger](FALCON-RESEARCH-RESULTS-20261214.json)

| Candidate | Stock gas | Independent replay | Bytes | Decision |
|---|---:|---:|---:|---|
| Stacked Moduli | 14,389 | 14,389 | 915 | Preserve |
| Compact Frame | 14,386 | 14,386 | 946 | Superseded |
| Complement Pair | 14,338 | 14,338 | 945 | Research leader |

The smaller cache saved three gas. Reusing the guards saved a further 48 across 16 iterations. The best measurement leaves 44 bytes of headroom and gaps of 4,339 gas to 9,999 and 10,878 to 3,460. The reductions are 58.63% from 34,658 and 69.91% from 47,650. Pursuing a different arithmetic representation is justified by the restricted subtotal above.

Both new candidates passed the stock source and opcode checks, 20 public, 37 shared/extended and 143 previous cases. Their archived runtimes passed all 1,033 local cases each. The public trace reproduced the respective gas costs with final stack height 13. The [boundary](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49337935929) and [non-transactional](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49337935943) jobs passed. The aggregate benchmark failed on the two historical opcode rejections baseline_optimized and dot_optimized. The two older optimized Fold Dot controls also exceeded the size cap. Official equivalence remains unresolved.

### compact_frame

* Source SHA-256 `14666be4b8c410c3ad7f3216703a3a2ba02dfd0c36b35d11dfe807d1f8945fff`
* [Runtime](compact_frame-runtime.hex) SHA-256 `733f6695d35464eb43ea1f1504191d1db91c51f38e4d2756d4964c2c30ca72b2`
* Witness SHA-256 `e63bec9153592ffca5f77da2c088d5fc06d55825487706d48a36281df57b4875`

### complement_pair

* Source SHA-256 `46450d68d7f5000ff3e84faf13adc0d1fa627bb82c539e0148747cef752e5ceb`
* [Runtime](complement_pair-runtime.hex) SHA-256 `0fe79a3cce4043e8c4c7559edf46f274c2975446809e75a76e9c6ba0513f6229`
* Witness SHA-256 `05b01a70ff7a434913e9026d1d93a107974d23e0180e62d406b91d83c260114a`
