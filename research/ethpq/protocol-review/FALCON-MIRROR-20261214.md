# Dense Falcon correlation and terminal stack scheduling

## Scope

Continue the 16,268-gas [Joint Guard](FALCON-GROUPED-GUARDS-20261214.md) control under the same 989-byte cap. A dense product modulo 2²⁵⁶−1 alone cannot recover the norm, even with a two-word checksum. This study retains both halves of an ordinary product and explicitly recovers the carries into and out of the center digit.

## Central coefficient identity

Let B = 65536, T = B¹⁶ and M = B²−1. For a vector of 16 magnitudes a, multiply its base-B packing by the packing in reverse order. The full integer product has a palindromic sequence of 31 coefficients before any base-B carries. Its center coefficient c is the sum of squares. Adding several such products preserves this property.

Write the full sum as A + c B¹⁵ + D T, with A and D the lower and upper 15 coefficients evaluated at B, without reducing the coefficients. Since their exponents are paired as i and 14−i, they have the same parity. B² = 1 modulo M therefore gives A = D modulo M.

Let A = a₀ + k B¹⁵ with a₀ < B¹⁵ and c + k = w + r B with w < B. The stored low and high halves are L = a₀ + w B¹⁵ and H = D + r. Consequently

    (H − a₀) mod M = k B + r
    c = w + r B − k

For up to four words, each lower coefficient has at most 60 products, and the center at most 64. With magnitudes at most 6144, k ≤ 34560 and r ≤ 36864. Thus the tag k B + r is strictly less than M. This makes both carries recoverable exactly, including the central overflows that a naive digit projection loses. The full sum is below T²/16 since each packed operand is at most 6144(T−1)/(B−1). Adding M times 2²²³ to H before subtracting a₀ prevents unsigned underflow without exceeding T.

## Candidates

* Mirror Product computes L with MUL and the residue q modulo T−1 with MULMOD. Then H = (q−L−[q<L]) modulo T. It recovers one energy per word.
* Mirror Sum adds the two low halves modulo T and the residues with ADDMOD modulo T−1, then recovers a single center for the two-word group. Bounds above cover both variants. Failed input guards still determine the final result on noncanonical words. Modular operations use only fixed nonzero divisors.
* Live Frame retains Joint Guard's exact loop body and exposes its full terminal stack to Yul as fourteen declared outputs. The program uses the two guards and total. The generator verifies the previous cleanup suffix before replacing the terminal interface, and all branch targets stay inside the generated expression. No assumptions about externally owned stack entries are required.

## Reproduction

In falcon-80, run python3 mirror_identity.py, python3 mirror_product.py and python3 live_frame.py. The identity test checks 20,000 four-word groups against exact integer sums, including uniform and maximum magnitudes. The two dense loop models each passed 262 scalar cases with a synthetic return. The supplementary local interpreter gained MOD and ADDMOD support. The pinned stock verifier, deployment and upstream submission are unchanged. Synthetic gas is excluded from selection.

## Measured decision

The [research job](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49311100645/job/151728556985) at def77562ad953edd7481e3b8290ec62b774d3c3d produced the following stock witness and independent replay results.

| Candidate | Gas | Bytes | Replay gas | Stack gas |
|---|---:|---:|---:|---:|
| Joint Guard control | 16,268 | 987 | 16,268 | 8,224 |
| Mirror Product | 23,676 | 837 | 23,676 | 12,688 |
| Mirror Sum | 21,170 | 797 | 21,170 | 11,238 |
| [Live Frame](falcon-80/live-frame.yul) | 16,237 | 973 | 16,237 | 8,193 |

Select Live Frame for further research. Removing the explicit cleanup saved 31 gas and 14 bytes. It leaves 16 bytes available. Sharing the carry recovery saved 2,506 gas over Mirror Product. Mirror Sum still spends 3,045 more gas on stack operations and 1,648 more on arithmetic and logic than Live Frame. Both dense variants are rejected on measured cost.

Each new runtime passed the stock source and opcode checks and 20 public, 37 shared/extended and 143 earlier concrete cases. The aggregate job failed because historical baseline_optimized and dot_optimized failed the opcode check. The older fold_dot_opt and fold_dot_opt_hot also exceeded the cap. All four remain excluded. No official equivalence or acceptance is claimed.

Run python3 check_terminal_result.py from this directory to check the [runtime](terminal-runtime.hex) and source against the [ledger](FALCON-RESEARCH-RESULTS-20261214.json), then replay the local cases. All three new runtimes passed 262 norm, three ABI and 768 alignment and invalid-guard cases each.

* Source SHA-256 `bc3b1c3b802d0d2dece602ceacf3d9487a4da2f2b339c4cbdbec2420061996da`
* Runtime SHA-256 `bdae3925462b25aae092f9bad21099a1ea7316e456f8b3c027333a05303ade27`
* Witness SHA-256 `ba37862c8e6c7e53a439e8bb559718ad438f3854e420743699dbee998ec562bd`

The gaps are 6,238 gas to 9,999 and 12,777 to 3,460. The unchanged loop still has the restricted 10,144 subtotal described in the Joint Guard study. This bound applies only to that fixed interface and masked products. A new representation must change the loop itself. Even eliminating all 1,504 multiplication and modular gas in isolation would leave 14,733 gas. Prioritize a representation that keeps validated lanes in the order needed by the norm, avoiding explicit reversal and repeated stack copies.
