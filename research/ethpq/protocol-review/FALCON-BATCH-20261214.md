# Batched Falcon square columns

## Why alignment can wait

[Shared Square](FALCON-SHARED-SQUARE-20261214.md) uses four disjoint masks per word. Each mask selects lanes at bit offsets 0, 32, 128 and 160 plus a common offset o in {0,16,64,80}. A square modulo 2²⁵⁶−1 rotates the digit positions by 2o bits. In radix 2³² the selected squares occupy digits zero and two after alignment. Distinct lanes have pair sums in {1,4,5,6} before the rotation. No mixed product reaches the selected digits.

Instead of aligning each word separately, let C(o) sum the modular squares from the same mask across two or four magnitude words. For each batch compute

    C(0) + (C(16) >> 32) + ((C(64) + (C(80) >> 32)) >> 128)

Each digit gets at most four ordered products per modular square. Even across all four words and all four masks the maximum is 64 × 6144² = 2,415,919,104 < 2³² − 1. The modular residues are exact cyclic convolutions. No digit carry occurs when adding the columns, including in bits discarded by shifts. Both desired digits fit even at the maximum rotation (224 through 255 for the upper one). Hence the result equals the sum of the individually aligned results. Adding the low and third digits yields the group energy with no overflow. The accumulated norm fits in 36 bits.

Twin Square handles both h−s words together and both b words together. Quad Square keeps all four magnitudes live and moves the b guard ahead of every square. This changes cursor and guard stack depths. It preserves the independent raw flags, precedence of h/s revert over b failure, ABI and inclusive threshold. Only canonical inputs need the arithmetic bound. All instructions on invalid data remain total and the final flags determine the result.

The [generator](falcon-80/batch_square.py) searches constant placements subject to DUP depth. The previous 944-gas body per pair becomes 908 or 890. Every eliminated alignment group saves three shifts with three immediate operands. The predicted body savings over 16 iterations are 576 and 864 gas.

## Further packing search

[check_folded_moduli.py](check_folded_moduli.py) tests all 32,571 pairs with 26 ≤ n ≤ 256 and 0 ≤ k < n. For a modulus 2ⁿ − 2ᵏ, a monomial beginning at bit j ≥ n reduces to one at k + ((j−k) mod (n−k)). Start from 16 unshifted input lanes. A diagonal requires at least 26 bits for 6144². Allow coincident diagonals. Exclude partially overlapping diagonal windows, any diagonal extending beyond n bits, and any cross term starting less than 26 bits from a diagonal. The search checks both pair and triple constraints when extending a set.

No modulus in this family admitted five lanes under those restrictions. The search permits some unrealistic layouts by ignoring secondary carries, so it only rules out this particular isolated-window design. Carry recovery, signed combinations and transformed inputs lie outside the model. Replacing the modulus alone does not remove the four-square requirement here.

## Reproduction

From this directory run python3 falcon-80/batch_square.py, python3 check_folded_moduli.py and python3 check_batch_result.py. The generator checks 20,000 sets of 64 magnitudes for each layout and 262 source model cases per layout. The last command checks source and runtime identity and replays each compiled runtime on 262 norm cases, three ABI cases and 768 alignment and invalid-guard cases.

## Pinned results

[Source commit](https://github.com/pawansatoshi/GenLayer-Agent/commit/7462fd2c868e7dc80f21b612e8886a0b3b8a855b) · [Stock witness and independent replay](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49327408911/job/151786924485) · [Ledger](FALCON-RESEARCH-RESULTS-20261214.json)

| Variant | Gas | Replay | Bytes | Selection |
|---|---:|---:|---:|---|
| Shared Square | 15,629 | 15,629 | 933 | Prior control |
| [Twin Square](falcon-80/twin-square.yul) | 15,053 | 15,053 | 915 | Superseded |
| [Quad Square](falcon-80/quad-square.yul) | 14,765 | 14,765 | 906 | Research leader |

Each new variant passed source and opcode checks, 20 public cases, 37 shared/extended cases and 143 earlier cases. Both archived runtimes passed the local replay above. The aggregate run failed on historical baseline_optimized and dot_optimized opcode rejections. The older fold_dot_opt and fold_dot_opt_hot controls exceeded 989 bytes. [Shared boundary](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49327408906) and [non-transactional](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49327408814) checks passed. Official equivalence remains unresolved.

Quad Square saved 432 gas in stack operations and 432 in arithmetic and logic. It leaves 83 bytes and needs another 4,766 gas reduction for 9,999 or 11,305 for 3,460. The profile still spends 7,233 on stack operations. The current explicit masking and normalization interface is the main obstacle. Even the 11,888 restricted subtotal in the previous study, adjusted downward by 9 gas per pair to omit three word merges, remains at 11,744. The batched implementation preserves all other outer operations in that calculation. This subtotal is conditional on retaining the same operations.

### twin_square

* Source SHA-256 `0ee175aa24905ed9c70954fd24117e81f2cb6dee89864d3830154e3504f51eac`
* [Runtime](twin_square-runtime.hex) SHA-256 `71dca04adf9f656c5d8285ae97b1cabecc28dcea83c6748d89371dae999062a4`
* Witness SHA-256 `e1d85f879705b8002f60ba43e86f40d79289c1cfc62ade10fb6a052fca8ba6f9`

### quad_square

* Source SHA-256 `0d34f603fb4d694afaa306c26881e25787ff629ea6a7944a0d539189b933ece3`
* [Runtime](quad_square-runtime.hex) SHA-256 `b038428e09cac9ce1d9e50cab71e842c41b015a9ccb207da699a5679688d5817`
* Witness SHA-256 `b1bc4ab6926ee7cbd67a29c5214447fd173ef29a80f4757937d2608ce7ed9c1b`
