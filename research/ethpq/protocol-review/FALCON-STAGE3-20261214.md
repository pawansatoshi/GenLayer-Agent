# Falcon Stage 3 · 14 December 2026

The prior research control is [Fold Tight](falcon-80/fold-tight.yul) at 19,999 gas and 828 bytes. The strict comparison target is 17,299 gas or less and at most 989 bytes. The [17,300 gas comparison](https://github.com/MuncleUscles/pnp.fun/issues/280#issuecomment-7660936280) is a reported Anvil measurement. This study does not independently certify that external runtime.

## What changed

The earlier cyclic dot product spent 12,801 gas on stack instructions on the public profile. I retained the Stage 2 offset reflection and generated a fixed stack schedule with reusable masks below the working words. The arithmetic and the instruction generator are in [stage3.py](falcon-80/stage3.py). The Yul sources use the compiler's [verbatim intrinsic](https://docs.soliditylang.org/en/latest/yul.html#verbatim) for the generated instructions. The unchanged pinned compiler still has to reproduce the runtime. The unchanged checker evaluates the complete emitted code, including every instruction in a generated block.

* Stack Pair uses ordinary reversal of eight 32-bit pairs, then two parity products per word. Stack Cycle replaces the final reversal with cyclic products. Both retain a Yul loop with typed inputs and outputs for the entire frame.
* Relative Cycle keeps the same cyclic arithmetic in an internal loop. The only branch in the expression goes back to its own JUMPDEST. PC plus the generated prefix length gives the same internal target independently of placement. Starting at offset 4 with stride 32 reaches 1028 after exactly 32 iterations. The loop restores all ten stack positions before the next iteration. The expression consumes no outside stack entries and returns three results. ABI checks and the final decision remain in Yul.
* Negative Cycle replaces a multiplication by 12289, swap and subtraction with multiplication by its additive inverse modulo 2^256 and addition. This saves one three-gas swap for each of the 32 blocks at a cost of 29 more immediate bytes. For a packed indicator f the complete expressions z - 12289 f and z + (2^256 - 12289) f are equal in the EVM word ring.

## Bounds and decision order

With R the repunit in base 65536, a raw word x contributes x OR (x + 20479 R) to the range accumulator. Any high bit set on input persists. Otherwise the biased sum cannot carry across lanes and a high bit signals a lane at least 12289. The h and s accumulator controls revert even if b or the norm fails. The b accumulator forces a false result on an otherwise well-formed call.

For canonical lanes z = h - s + 14336 lies in [2048,26624]. Adding 18432 moves the h>=s decision to bit 15. Correcting z by 12289 when set leaves 2047 plus the canonical difference. The second word starts at b + 2047. Both lie in [2047,14335]. Reflecting around 8191.5 when bit 13 is set, then removing 2047, gives a magnitude in [0,6144]. See [Stage 2](FALCON-STAGE2-20261214.md) for the scalar identity.

Let B = 2^32. The two swaps send pair index i to i XOR 3, which equals 3-i modulo 8. Multiplication modulo B^8-1 implements cyclic convolution. Only self-products land at digit three for the low half of each pair. The high halves each carry a factor 2^16, so their products land at digit four. Shift their product right by 32 before addition. No discarded digit contributes to the target. Each cyclic digit is at most 8 × 6144² per product, strictly below B-1. The four products together are bounded by 32 × 6144² = 1,207,959,552, so no carry enters the selected digit. The entire sum is bounded by 1024 × 6144² = 38,654,705,664. The comparison remains inclusive at 34,034,726.

## Reproduction

In falcon-80 run python3 stage3.py, python3 test_stage3.py and python3 audit_stage3.py. The frame tests exercised 32,768 blocks per layout against independent scalar arithmetic. The closed-loop models each processed 262 cases, including norms at the threshold and one unit on either side. They use a synthetic return during this local check. Their gas counts are excluded from runtime selection. The pinned research workflow retains the earlier variants and adds all four candidates. A measured candidate must pass the unchanged stock source and opcode checks, 20 public cases, 37 shared/extended cases and 143 earlier concrete cases, followed by stock worst-case analysis and fresh independent Anvil replay. These suite counts can overlap.

## Measured results

[Completed PR benchmark](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49284284390/job/151634766227) at [1febda8](https://github.com/pawansatoshi/GenLayer-Agent/commit/1febda8514a185380bdb4ac9570f4057bd02efa9) · [ledger](FALCON-RESEARCH-RESULTS-20261214.json) · [shared boundary checks](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49284284437)

| Candidate | Execution gas | Runtime bytes | Fresh Anvil replay | Decision |
|---|---:|---:|---:|---|
| Stack Pair | 20,291 | 805 | 20,291 | Slower than control |
| Stack Cycle | 20,041 | 863 | 20,041 | Slower than control |
| Relative Cycle | 17,291 | 842 | 17,291 | Retain as smaller alternative |
| [Negative Cycle](falcon-80/negative-cycle.yul) | **17,195** | **871** | **17,195** | Selected |

Both closed-loop candidates beat the comparison. Retaining the frame through the loop saved 2,750 gas versus Stack Cycle. The negative correction saved the predicted 96 more. The winner saves 2,804 gas (14.02%) versus Fold Tight, 50.39% versus Sparse Diagonals and 63.91% versus the original submission. It is 105 gas below the external figure and has 118 spare bytes.

The pinned Yul compiler was solc 0.8.37+commit.f401782d, optimization off, runs 200, via IR false. All four new rows passed the finite suites, stock gas analysis and independent replay. The aggregate workflow remains red because baseline_optimized and dot_optimized remain rejected. Two older optimized Fold Dot controls were over the byte cap. No check was disabled. Formal equivalence and official acceptance remain unconfirmed.

Run python3 check_stage3_result.py here to check the [archived runtime](stage3-runtime.hex) and source digests and repeat 262 norm cases and three ABI checks in a separate Python interpreter for this opcode subset. All 265 passed. Maximum observed local cost matched the stock witness. The local sample by itself cannot establish a worst-case bound.

* Source SHA-256 `22ebfa702169628b40b0faa77009144e963ffe8bcfe5677f2c3946ba04b921c8`
* Runtime SHA-256 `bc9aa95478d962da6b188ed91c976259e5aee7811afc8aea12bf6121e7853d66`
* Witness calldata SHA-256 `1c2e4dd86877949ad582433132f098d25f1c9c69847393e4deb1edd38d200972`

The public profile attributes 8,828 gas to stack operations, 6,186 to other arithmetic and logic, 1,504 to multiplication and modular arithmetic and 374 to control flow. Saving 7,196 more is needed for a strict sub-10,000 result. The 3,460 goal is 13,735 gas away.
