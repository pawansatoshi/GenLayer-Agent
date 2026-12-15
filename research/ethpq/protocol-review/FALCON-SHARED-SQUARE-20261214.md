# Falcon shared cyclic squares

## Which collisions are safe?

The earlier ring-search.py excluded two different diagonal terms at the same exponent. For a norm, squares may add together. Only mixed products must avoid the selected windows. The earlier three-element result applies to its stricter search.

Let B = 2³² and U = B⁸ − 1. Start with the same validated magnitudes as [Live Frame](FALCON-MIRROR-20261214.md). Select four 16-bit lanes using a mask at bit positions 0, 32, 128 and 160. Their base-B exponents are 0, 1, 4 and 5. Square modulo U. Doubling the exponents places the squares at 0, 2, 0 and 2. Distinct pairs sum to 1, 4, 5, 5, 6 and 1 modulo eight. Thus digits zero and two contain only squares.

Shift the mask left by o = 0, 16, 64 or 80 bits. These four masks partition all lanes. Squaring rotates each result by 2o bits, always a whole number of base-B digits. Both target digits remain in range because 64 + 160 = 224. Ordinary right shifts by 2o restore them. The high pair shares a final shift by 128. The code combines four words before extracting and adding digits zero and two. Every digit of one group has at most four ordered products. Across sixteen groups the maximum is 64 × 6144² = 2,415,919,104, below B − 1. No carry can affect either projection. The final low 32 bits after adding the 64-bit shift give the exact sum. The full total remains bounded by 1024 × 6144².

All changes occur after the magnitude conversion and before accumulation. Invalid h or s still forces revert, invalid b forces false on otherwise valid input and the threshold remains inclusive. The original ABI and final branch order remain unchanged.

## What this can save

The old dot used 133 gas per word. The shared square uses 122. Extracting two digits costs six extra gas per four words. The loop therefore saves 16 × (4 × 11 − 6) = 608 gas before any change to setup.

Run python3 check_square_layout.py for an independent search over 1,820 quartets and 4,368 five-element groups on the full 16-lane ring. With 32-bit windows reserved for squares, mixed terms at offsets 0 or ±16 bits overlap the result. The search allows coincident squares. It finds 32 admissible quartets including eight with both parities. No admissible five-element set exists. The exclusion extends to larger sets by taking subsets. No two disjoint admissible quartets can share all their unshifted result windows without interference.

For the fixed outer code excluding the final projection and pointer update, 423 gas per iteration remains. Four words require at least 16 squares in this masked model. Charging only MULMOD (8), a modulus operand (3), mask operand and AND (6), and duplication for squaring (3) gives 16 × (423 + 16 × 20) = 11,888 gas. This assumes independent explicit masks and the same outer code. It says nothing universal about other encodings or algorithms. A sub-10,000 design must change some of these assumptions.

## Reproduction

Run python3 falcon-80/shared_square.py to regenerate the source from Live Frame and check 20,000 groups of 64 magnitudes plus 262 synthetic loop cases. The local model excludes the real ABI and cannot establish a benchmark. The [research workflow](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49314870347) measures the compiled candidate at 92bc2ccdd331a2f05c49c0d4689eb4a75616ca87.

## Measured result and decision

[Completed job](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49314870347/job/151742017199) · [Source](falcon-80/shared-square.yul) · [Runtime](square-runtime.hex) · [Ledger](FALCON-RESEARCH-RESULTS-20261214.json)

| Candidate | Stock gas | Independent replay | Bytes |
|---|---:|---:|---:|
| Live Frame | 16,237 | 16,237 | 973 |
| Shared Square | 15,629 | 15,629 | 933 |

Select Shared Square for research. Stack gas fell by 528 and other arithmetic and logic by 1,104. Multiplication and modular gas rose by 1,024. The net saving matches the prediction. The compiler left 56 bytes of headroom. The remaining gaps are 5,630 to 9,999 and 12,169 to 3,460.

The new candidate passed the stock source and opcode checks and all 20 public, 37 shared/extended and 143 prior concrete cases. The aggregate workflow failed on the two historical optimized opcode rejections. Two earlier optimized Fold Dot variants remain over the cap. [Shared boundary](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49314870063) and [non-transactional](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49314870259) checks passed. No official equivalence verdict or submission.

Run python3 check_square_result.py to verify the archived identities and repeat 262 norm, three ABI and 768 alignment and guard cases. These finite checks passed.

* Source SHA-256 `2336c5f1a78b5b2e462a890e0d41ef156cc7e17d625069f0cb405cb7b26bfdf4`
* Runtime SHA-256 `8b99f2518a2caba80b3036d449ba4a696305e94abed882ce50a33a992d984fc5`
* Witness SHA-256 `20e0a08ba66f72b956bb15e93e43cdd8367c0f64e6a55f12a34c41ba14b93f91`
