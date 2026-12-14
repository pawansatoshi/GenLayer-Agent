# Falcon Stage 4 · grouped coefficient guards

The [previous control](FALCON-PAIR-ROUTES-20261214.md) measured 16,369 execution gas and 959 bytes. This round measures the cost of combining guards across words while the two-word cyclic projection stays fixed. The strict target is 9,999 gas with a 989-byte cap.

## Correctness and scheduling

For each lane x the top bit of x OR (x+20479) detects x ≥ 12289. Any pre-existing input high bit is retained even if packed addition carries. When all high bits start clear, no addition can cross lanes. Bitwise OR is associative, so the same accumulator may check both h words and both s words at once. The b words retain their separate accumulator. The final h/s revert still takes precedence over b failure or excess norm. No input bypasses the checks.

Joint Guard puts all four raw difference inputs on the stack at once and merges their guards. After computing the first word's product, exchanging stack positions exposes the second difference in reverse order. The canonical centered representative c(t) is unique in [−6144,6144] modulo 12289. This interval is symmetric, hence c(−t) = −c(t). Magnitude and square are identical. The generator also combines the two b checks. Its higher peak stack demand permits fewer cached constants.

Staged Guard computes the two raw differences before either dot product, reducing pressure on the constant cache. Paired B retains the earlier h/s schedule and groups only the b checks. Both trade three extra body gas per iteration for a smaller code layout. The [generator](falcon-80/guard_groups.py) uses the existing compiler intrinsic and the unchanged [two-word bounds](FALCON-STAGE4-20261214.md). Predicted loop-only savings are 96 gas for Joint Guard and 48 for the alternatives over 16 iterations. Runtime selection includes the entire prologue, loop and return.

## Two excluded arithmetic shortcuts

**Dense products plus pair sums.** Set s and b to zero and fill h with 16 repetitions of two constant 16-lane words. Use constants (1, 513) for input A and (256, 258) for input B. Both word pairs sum to 514 per lane. Put R = (2²⁵⁶−1)/65535. Every permutation of a constant word xR is unchanged. Since 1² and 256² agree modulo 65535, and 513² and 258² do too, each dense cyclic product agrees modulo 2²⁵⁶−1. Nevertheless the exact norms are 67,371,520 and 33,817,600. The first exceeds 34,034,726 and the second passes. A combined checksum per pair does not repair the loss. This example does not rule out separately retained per-word information.

**Unequal packing gaps.** Suppose nonnegative coefficients are shifted by arbitrary integer exponents in a 256-bit cyclic word. Pair them with complementary exponents so every square lands at bit k. A gap g between consecutive exponents then places an ordered cross term at k+g modulo 256. For n ≥ 9 terms an exact isolated digit needs at least 29 bits because 9 × 6144² exceeds 2²⁸. Yet the shortest cyclic gap is at most floor(256/9) = 28. The cross term collides even for unequal gaps. This argument concerns isolated nonnegative products without cancellation or carry recovery. It is not a general lower bound.

Run python3 guard_certificate.py and python3 guard_groups.py from falcon-80. The certificate checks 24,577 differences, 65,536 lane values, both model restrictions and schedule costs. The generator compares local models with 262 scalar cases each. Synthetic gas is excluded from selection.

## Compiled results

[Completed benchmark at b6f489d](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49297878432/job/151682191121) · [Shared boundary job](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49297878411) · [Ledger](FALCON-RESEARCH-RESULTS-20261214.json)

| Candidate | Gas | Bytes | Independent Anvil gas | Selection |
|---|---:|---:|---:|---|
| Joint Decision | 16,369 | 959 | 16,369 | Previous control |
| [Joint Guard](falcon-80/joint-guard.yul) | 16,268 | 987 | 16,268 | Best gas |
| Staged Guard | 16,321 | 958 | 16,321 | Smaller alternative |
| Paired B | 16,321 | 958 | 16,321 | Smaller alternative |

Joint Guard saves 96 gas in the loop and five gas from one fewer cached constant to push and pop. It has two bytes of headroom. The smaller alternatives have 31. The public profile shows stack gas fell from 8,325 to 8,224. The remaining reduction is 6,269 gas for 9,999 and 12,808 for 3,460.

Each new candidate passed the stock source and opcode checks, 20 public cases, 37 shared/extended and 143 earlier concrete cases. The pinned benchmark confirmed the independent witness replay. The two older optimized rejections keep the overall workflow red, and two older optimized Fold Dot controls remain over the size cap. There is no official equivalence verdict or acceptance.

Run python3 check_group_result.py from this directory for the [archived runtime](group-runtime.hex). The script verifies source and runtime hashes and repeats 265 local cases and 768 additional alignment and guard checks. The same supplementary interpreter passed all three variants. Finite checks do not establish equivalence.

* Source SHA-256 `c4e3d1a96323e6ffa918b93b9dc1d0ebb19dc2518abf763e9a5a279f8fd78a82`
* Runtime SHA-256 `0955e21c6b32f64da3ad6441fb1d548b9803c46ca80a46813f2f6a1259fe2b0c`
* Witness SHA-256 `e63bec9153592ffca5f77da2c088d5fc06d55825487706d48a36281df57b4875`

The earlier 10,240 figure was conditional on fixed outer costs. Joint Guard reduces that component by six gas per iteration, giving 16 × (450 + 184) = 10,144 for the revised restricted model. This only counts outer operations and eight explicitly masked modular products. It does not establish a universal bound.
