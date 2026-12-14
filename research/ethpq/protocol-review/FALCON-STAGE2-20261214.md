# Falcon stage 2 · 14 December 2026

Starting point [Literal, 21535 gas and 849 bytes](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49253174667/job/151528113068). A strict sub-20000 measurement requires at least 1536 gas saved. The final 3460 objective and 989-byte cap remain unchanged.

## Offset reflection

For k in {13,14,15}, set A = 2^k - 6145 and M = 2^(k+1)-1. Then M = 2A+12289. For a canonical residue x, the shifted value u=x+A fits k+1 bits. Bit k is set exactly when x>=6145. XOR u with M if set and with zero otherwise, then subtract A. The results are respectively 12289-x and x. Neither subtraction borrows. This removes the old conditional correction mask.

For h-s let z=h+12289+A-s. Its range is [A+1,A+24577], inside a 16-bit lane. Adding 32768-12289-A (subtracting its magnitude for negative values) puts the comparison in [20480,45056]. Bit 15 detects h>=s, so subtracting 12289 times this indicator from z yields A plus the canonical difference. The original guard accumulators, decision order, ABI and threshold stay intact. Run python3 fold-check.py in falcon-80. Each k passed 24577 differences, 12289 residues and 10000 mixed packed cases.

Low and Full shift then project. Mid projects then shifts. Dot applies the low shift to shared pair reversal. The two optimized controls test whether solc can schedule these new inlined expressions within the unchanged stock restrictions. Any rejection is final for that variant. See [prior bounds](FALCON-ENERGY-20261214.md) for the two norm kernels.

## Constant cost experiment

Fold Low reduced costs by 576 gas. Its profile still contains 128 SHLs although the source uses no left shifts. Compare the default 200 runs against 1000000 (the stock maximum) to test compiler literal costs. Suffix _hot changes only the compiler run count. Suffix _opt enables standard optimization. A full literal guard variant also removes the live bias variable.

Fold Add reassociates h + bias - s and adds the negated packed offset modulo 2^256. The intermediate difference may wrap, but the complete word is identical in the residue ring. Fold Tight uses the same identity with 28-bit projections. Each selected digit holds four nonnegative squares, at most 150994944 < 2^28. The wider bounds on non-selected coefficients still apply. The existing wide-column-identities.mjs checks these windows.
