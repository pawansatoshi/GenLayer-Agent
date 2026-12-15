# Falcon deferred subtotal reduction

## Exact accumulator

[Quad Square](FALCON-BATCH-20261214.md) computes 64 squares per iteration. Its radix-2³² digits at positions zero and two each contain 32 of those squares. Every intermediate digit is bounded by 64 × 6144² < 2³² − 1 as in the previous analysis.

[Deferred Square](falcon-80/deferred_square.py) masks both output digits in one operation with (2³² − 1)(1 + 2⁶⁴). Accumulating the resulting words over 16 iterations yields A + 2⁶⁴ B. Each subtotal is at most 512 × 6144² < 2³⁵, so no carry can enter B and no EVM overflow can occur. Reduction modulo 2⁶⁴ − 1 gives A + B exactly because the full sum is below 2³⁶. This saves a duplicate, shift amount, shift and addition per iteration at the cost of one final modular reduction and its operand. The divisor is a nonzero constant. Invalid inputs are still handled by the original separate flags, with h/s revert before b failure and the same inclusive norm comparison.

[Stacked Moduli](falcon-80/stacked_moduli.py) starts the last column with a partial sum and four unused magnitude words. A breadth-first search represents them as a and x, with u for the modulus. Its operations push u, swap, reduce xu to a square contribution, or merge two a entries. State equivalence uses the same mask for all four words and commutativity of addition. Each full schedule has four modulus pushes, four square operations and four additions, so minimizing path length minimizes swaps in this model. Pushing all four moduli first reduces eight swaps to four. The final sum is unchanged, and peak depth is checked during code generation.

## Can three products replace four?

The [binary mask search](check_three_squares.py) permits the same lane in multiple squares. The [independent factor search](check_mask_products.py) allows different masks on each side of each cyclic product. Both allow rational linear combinations for each output window, using the same weights for that window's diagonal and overlapping cross terms. They assume fixed lane positions, modulus 2²⁵⁶ − 1 and exact cancellation before carry propagation.

Represent lane i by the left and right binary mask vectors Lᵢ and Rᵢ. Its diagonal in window i mod 8 must have weight one on the componentwise product LᵢRᵢ. For distinct i and j the mixed term has vector LᵢRⱼ + LⱼRᵢ. Require weight zero in windows floor((i+j)/2) and ceil((i+j)/2) modulo eight. These coincide for even sums. Odd sums start halfway through a window and overlap both. With identical factors, divide each homogeneous mixed equation by two.

A consistent rational system has a solution obtained from independent rows, completing the system with unit rows that set free variables to zero. The independent factor search enumerates all such full rank systems of dimension two or three, with row entries 0, 1 or 2. Only binary rows may have right side one. Integer determinants give exact signatures of all zero and unit evaluations. For identical masks, the three-dimensional binary determinants have absolute value at most six by expansion. Each search extends lane assignments only while every window retains a possible signature. The first lane is canonicalized by renaming products and swapping their factors.

With three identical-factor squares, no prefix longer than eight lanes survives. With independent masks the limits are four lanes for two products and nine for three. This excludes full 16-lane solutions under the specified equations. It does not exclude permutations, combined windows with carry recovery, other rings, or nonlinear encodings.

## Reproduction

Run python3 falcon-80/deferred_square.py and python3 falcon-80/stacked_moduli.py. The first checks 20,000 packed totals including the maximum. Both check 262 synthetic model cases. Run python3 check_three_squares.py and python3 check_mask_products.py for the finite searches. Run python3 check_deferred_result.py to verify the compiled artifact identities and repeat 262 norm, three ABI and 768 alignment and invalid-guard cases per runtime. The synthetic model is excluded from selection.

## Pinned measurements

[Research benchmark](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49333544680/job/151808993593) · [Source commit](https://github.com/pawansatoshi/GenLayer-Agent/commit/5a723653b711b6d302a4068785482579cb66b15e) · [Ledger](FALCON-RESEARCH-RESULTS-20261214.json)

| Candidate | Stock gas | Independent replay | Bytes | Decision |
|---|---:|---:|---:|---|
| Quad Square | 14,765 | 14,765 | 906 | Preserved |
| [Deferred Square](falcon-80/deferred-square.yul) | 14,581 | 14,581 | 919 | Superseded |
| [Stacked Moduli](falcon-80/stacked-moduli.yul) | 14,389 | 14,389 | 915 | Research leader |

Deferral saved 192 gas in the loop and spent eight on the final operation and operand. The stack schedule saved another 192 gas. Combined savings are 376 gas. The runtime has 74 bytes of headroom. Reaching 9,999 requires another 4,390 gas reduction. Reaching 3,460 requires 10,929. Stack operations still consume 6,948 gas in the public profile.

Each candidate passed the stock source and opcode checks, 20 public, 37 shared/extended and 143 previous cases, independent witness replay and the supplemental local cases above. The [shared boundary](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49333544611) and [non-transactional](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49333544642) jobs passed. The overall benchmark failed on the historical baseline_optimized and dot_optimized opcode rejections. The historical fold_dot_opt and fold_dot_opt_hot controls exceeded the byte cap. No official equivalence verdict or acceptance is claimed.

### deferred_square

* Source SHA-256 `3a2b4bf3e72b0e9bece0a5404333a1b9a473ed2a8002bb26c96c6a6a5d5a161f`
* [Runtime](deferred_square-runtime.hex) SHA-256 `dfb961110ab2d37882ec2130b9bcb9b66d43d5bd0d64f669718fb392f468aedf`
* Witness SHA-256 `e63bec9153592ffca5f77da2c088d5fc06d55825487706d48a36281df57b4875`

### stacked_moduli

* Source SHA-256 `c7bc7302648cd1e6cbf95c0c999f5455a65b593b70c222ba2625e61e12a1cd14`
* [Runtime](stacked_moduli-runtime.hex) SHA-256 `77d7971123d2fb2467e571c50565d7f1e82f5a8897a8d88ef26b893ef59dfbc9`
* Witness SHA-256 `7dacd0dc60654d8ad94400528c735936072115d932ca6b8e2aa24019a6bfb533`
