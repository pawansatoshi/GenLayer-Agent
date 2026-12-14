# Falcon stage 2 · 14 December 2026

Starting point [Literal, 21535 gas and 849 bytes](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49253174667/job/151528113068). A strict sub-20000 measurement requires at least 1536 gas saved. The final 3460 objective and 989-byte cap remain unchanged.

## Offset reflection

For k in {13,14,15}, set A = 2^k - 6145 and M = 2^(k+1)-1. Then M = 2A+12289. For a canonical residue x, the shifted value u=x+A fits k+1 bits. Bit k is set exactly when x>=6145. XOR u with M if set and with zero otherwise, then subtract A. The results are respectively 12289-x and x. Neither subtraction borrows. This removes the old conditional correction mask.

For h-s let z=h+12289+A-s. Its range is [A+1,A+24577], inside a 16-bit lane. Adding 32768-12289-A (subtracting its magnitude for negative values) puts the comparison in [20480,45056]. Bit 15 detects h>=s, so subtracting 12289 times this indicator from z yields A plus the canonical difference. The original guard accumulators, decision order, ABI and threshold stay intact. Run python3 fold-check.py in falcon-80. Each k passed 24577 differences, 12289 residues and 10000 mixed packed cases.

Low and Full shift then project. Mid projects then shifts. Dot applies the low shift to shared pair reversal. The two optimized controls test whether solc can schedule these new inlined expressions within the unchanged stock restrictions. Any rejection is final for that variant. See [prior bounds](FALCON-ENERGY-20261214.md) for the two norm kernels.

## Constant cost experiment

Fold Low reduced costs by 576 gas. Its profile still contains 128 SHLs although the source uses no left shifts. Compare the default 200 runs against 1000000 (the stock maximum) to test compiler literal costs. Suffix _hot changes only the compiler run count. Suffix _opt enables standard optimization. A full literal guard variant also removes the live bias variable.

Fold Add reassociates h + bias - s and adds the negated packed offset modulo 2^256. The intermediate difference may wrap, but the complete word is identical in the residue ring. Fold Tight uses the same identity with 28-bit projections. Each selected digit holds four nonnegative squares, at most 150994944 < 2^28. The wider bounds on non-selected coefficients still apply. The existing wide-column-identities.mjs checks these windows.

## Measured result

[Benchmark at c33817f](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49256275937/job/151538636785) · [Source](falcon-80/fold-tight.yul) · [Ledger](FALCON-RESEARCH-RESULTS-20261214.json)

**Stage 2 reached with 19,999 execution gas and 828 bytes.** Fold Tight saves 1,536 gas (7.133%) relative to Literal and leaves 161 bytes. The default 200-run configuration and the 1,000,000-run configuration produced the same runtime SHA-256. Retain 200 runs with optimization off. The offset identity and arithmetic scheduling together reduced costs. Run count alone did not help. Relative to Fold Low, stack operations fell by 576 gas and arithmetic/logic by 384. The public input profile has 9,959 stack gas and 671 control gas.

| Variant | Gas | Bytes | Result |
|---|---:|---:|---|
| fold_low | 20959 | 836 | retained for comparison |
| fold_full | 20959 | 839 | retained for comparison |
| fold_mid | 20959 | 842 | retained for comparison |
| fold_dot | 21585 | 735 | retained for comparison |
| fold_low_opt | 22107 | 922 | retained for comparison |
| fold_dot_opt | ineligible | 1029 | byte cap exceeded |
| literal_hot | 21535 | 849 | retained for comparison |
| fold_low_hot | 20959 | 836 | retained for comparison |
| fold_full_hot | 20959 | 839 | retained for comparison |
| fold_low_opt_hot | 22107 | 922 | retained for comparison |
| fold_dot_opt_hot | ineligible | 1029 | byte cap exceeded |
| fold_literals | 21535 | 906 | retained for comparison |
| fold_add | 20575 | 898 | retained for comparison |
| fold_tight | 19999 | 828 | selected |
| fold_add_hot | 20575 | 898 | retained for comparison |
| fold_tight_hot | 19999 | 828 | retained for comparison |

* Source SHA-256 `aa21390f41a5b299f2cadc41862925486fb08f15d23ed63d367e3910acb544fe`
* Runtime SHA-256 `fad19cbd4fe7791962923783f6abe3193beb9b4396c4987168117776b28fdb58`
* Stock witness calldata SHA-256 `64faed95b7ffd6a2aa2fe3b492c053603f616af583f1f83949eb565d48baeae3`

The stock source check and finite 20 public, 37 shared/extended and 143 previous cases passed. The stock gas witness matched Anvil/revm and an additional fresh replay. The benchmark job remains red because baseline_optimized and dot_optimized were rejected. Both optimized Fold Dot builds also exceeded 989 bytes. The shared boundary and non-transactional jobs passed. No official equivalence or competition acceptance is claimed.

The runtime hex was recorded by the high-runs control and checked against the identical default runtime digest. Run python3 check_stage2_runtime.py from this directory for a supplemental local audit. This limited interpreter replays the emitted bytecode directly, independently sums opcode costs including memory expansion, and checks scalar results. It passed 135 cases including the exact threshold and adjacent norms, invalid coefficients, short calldata, wrong selector and nonzero value. Maximum observed cost was 19,999. The official toolchain remains unchanged.

Strictly below 17,300 requires another 2,700 gas. The final 3,460 goal requires 16,539 gas saved. Previous sources remain preserved.
