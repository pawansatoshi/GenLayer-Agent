# Falcon Stage 4 study · 14 December 2026

The starting point is [Negative Cycle](falcon-80/negative-cycle.yul), measured at 17,195 gas and 871 bytes. The next milestone is at most 9,999 gas with a 989-byte limit. The final 3,460 objective remains in force.

## Two-block schedules

Each of 16 iterations reads two successive 32-byte words from each input, so the loop covers exactly the original 32 positions. The original two guard accumulators remain separate. A failed h or s guard reverts before the b guard or the inclusive threshold can affect the result. The [Stage 3 proof](FALCON-STAGE3-20261214.md) covers the unchanged centering, cyclic reversal and parity products.

* Double Cycle repeats the exact Stage 3 arithmetic twice before testing the loop condition. It keeps ten long constants under the working frame and the internal jump destination under those constants.
* Fused Cycle postpones digit extraction until after the addition of both packed products. The additional intermediate increases stack depth by one during the second block. The second product's stack references are adjusted for that extra word.

Each of eight products across two blocks contributes at most eight products of magnitudes per digit. The maximum combined digit is 64 × 6144² = 2,415,919,104 < 2³². No lower digit carries into digit three. Modulo 2²⁵⁶ overflow above the last digit cannot affect digit three. The unprojected values are only added after the high parity terms are aligned. This permits one projection per 64 norm terms. The eventual full energy is below 2³⁶. Invalid words do not need the magnitude bounds because the raw guards take priority and the arithmetic has no data-dependent branch.

## Search and limits

Run python3 stage4_bounds.py from falcon-80. The exact search evaluated 3,289 feasible resident-constant subsets for Double and 3,278 for Fused with five to ten entries. It orders the most depth-constrained constants first, checking every DUP index. With ten entries the loop target uses DUP16. The shortest internal blocks measured 852 and 843 bytes respectively. A three-copy version under this same literal-caching model needs at least 945 bytes before the existing 123-byte wrapper. This optimistic count charges one byte per reuse, with no stack limit and no loop plumbing.

In a single extracted digit of an ordinary eight-digit cyclic product, each position i must pair with k−i modulo eight to give all eight squares. Of 40,320 permutations, exactly eight work, each with four distinct displacements. Splitting into just two masks and rotating each by a constant cannot implement any of them. The existing two swaps produce one valid permutation.

Another possible shortcut is to transform the word using carry-free cyclic multiplications by constants before multiplying two transformed copies. For fixed shifts a and b, terms from positions i and j arrive at i+j+a+b modulo eight. Consequently any integer linear combination of such digit projections has the same weight for all ordered pairs with the same sum. The coefficient on x₀² would need to be one, forcing two on x₁x₇, which should be zero. This excludes that particular shortcut. Noncirculant permutations, nonlinear operations and representations exploiting carries lie outside the argument.

The Fused schedule spends 1,006 gas per pair before control flow. Even assigning zero cost to all four two-swap permutations per pair leaves 16 × (1006 − 4 × 66) = 11,872 gas. This is a diagnostic for one architecture. It cannot establish a universal Falcon gas limit. Reaching 9,999 calls for a change that also removes substantial normalization, guard, product or stack work.

Run python3 audit_stage4.py for the local loop models with a synthetic postlude. All three passed 262 scalar cases. Use the stock pinned research job for selection and the separate compiled-bytecode check for corroboration. Model gas is excluded from the selection.

## Measured comparison and fixed pointer

The [first completed job](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49286232149/job/151641687914) measured Double at 16,852 gas and 975 bytes and Fused at 16,660 gas and 966 bytes. Both passed fresh witness replay. The combined projection saved exactly 192 gas.

Stride Cycle keeps p unchanged during each pair. The second set of word addresses is p+32, p+1056 and p+2080. Advancing by 64 after the entire pair visits the same words. Two fewer swaps per pair predict another 96 gas saved. The model passed the same 262 cases before compilation.

## Selection

[Completed pinned benchmark](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49287846739/job/151647160851) · [Shared boundary job](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49287846744) · [Ledger](FALCON-RESEARCH-RESULTS-20261214.json)

| Candidate | Bytes | Stock worst case | Fresh Anvil replay | Decision |
|---|---:|---:|---:|---|
| Negative Cycle | 871 | 17,195 | 17,195 | Preserve control |
| Double Cycle | 975 | 16,852 | 16,852 | Slower |
| Fused Cycle | 966 | 16,660 | 16,660 | Slower |
| [Stride Cycle](falcon-80/stride-cycle.yul) | 964 | 16,564 | 16,564 | Select for research |

The fixed pointer saved 96 gas as predicted. Stride Cycle is 631 gas below the previous control, 736 below the reported 17,300 figure, 52.21% below Sparse Diagonals and 65.24% below the original. It needs another 6,565 gas saved for Stage 4 and 13,104 for the final target. It has 25 spare bytes.

The three new variants passed the unchanged 20 public, 37 shared/extended and 143 earlier concrete cases, source and opcode checks and witness replay. The aggregate job still fails on the two historical optimized rejections. Two older optimized Fold Dot controls also exceed the byte cap. This is research evidence only. No formal equivalence approval or upstream action occurred.

Run python3 check_stage4_result.py and python3 check_stage4_boundaries.py from this directory. The first rechecks the source and [runtime](stage4-runtime.hex) digests and executes 265 local cases. The second adds 768 cases covering all 32 shifts of threshold-adjacent inputs, bad coefficients at either end of each input word and the priority of h/s errors over b failure. Both passed. These supplementary checks do not certify equivalence.

* Runtime SHA-256 `fcf587597ee8dc9d02dfde40a5517dce7578abb828cd72440161b4b6e163c96b`
* Source SHA-256 `89931cdc28034014a983a54a8ac2593c4062108317a48360cf7a40a9d83831a6`
* Stock witness SHA-256 `71aa2485283afb582bbd50da3f8add2fad404c0d65a96295ae91103a1f2ddaee`

The Stride loop body costs exactly 1,000 gas per pair. Its four permutations cost 264, leaving 11,776 across 16 iterations before control flow even under the zero-cost permutation assumption. The public profile assigns 8,517 gas to stack operations and only 198 to control flow. No further costed change in the tested layout family closes the gap.
