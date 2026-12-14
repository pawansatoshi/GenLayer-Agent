# Falcon Stage 4 · pair routing follow-up · 14 December 2026

[Stride Cycle](FALCON-STAGE4-20261214.md) starts at 16,564 gas and 964 bytes. All three variants preserve its unrolled two-block loop, complete raw guards and inclusive threshold. The [generator](falcon-80/pair_routes.py) emits typed Yul expressions using the existing stack scheduler. No checker, competition submission or verifier was changed.

## Algebra and stack scheduling

Write the eight 32-bit pairs of one magnitude word as x indexed by i in 0..7. Low and high halves are projected separately. If two permutations f and g satisfy f(i)+g(j) = 3 modulo 8 exactly when i=j, the selected digit of their cyclic product is the corresponding sum of squares. The previous bound 64 × 6144² = 2,415,919,104 < 2³² ensures lower digits cannot carry into the selected digit even after combining two blocks. High halves contribute an extra factor 2³², removed by the same shift as before.

* Direct Route uses f(i)=i and g(j)=j XOR 3. For the first exchange, retain x on the stack and duplicate it directly from depth two for the second branch. The original sequence duplicated x twice up front and swapped once. The change saves three gas per word across 64 words.
* Split Route uses f(i)=i XOR 1 and g(j)=j XOR 2. Since (i XOR 1) XOR 3 equals i XOR 2, this yields the same diagonal. The distribution requires one extra exchange. This is an independent layout control.
* Joint Decision uses Direct Route. The bad b mask and the Boolean norm excess flag are ORed, then tested for zero. OR is zero exactly when both arguments are zero. Invalid h or s still reverts first.

## Why the dense shortcut failed

A single cyclic product on all 16 packed lanes would avoid explicit low/high projections. Consider two entire canonical inputs with s zero and both h and b constant, all ones in the first input and all 256 in the second. For R = (2²⁵⁶ − 1)/65535, each word is aR and all permutations leave it unchanged. Since 256² − 1 = 65535, the product difference 65535 R² is zero modulo 2²⁵⁶ − 1. All observations from just these products coincide. The true norms are 1,024 and 67,108,864, on opposite sides of the acceptance threshold. Additional information is necessary.

Uniform radix convolution with a full isolated digit needs at least 29 bits per digit to handle nine maximum squares, so nine such digits require 261 bits. The exact enumeration permits at most eight lanes for that particular model. A second cost check holds the current 456 gas of outer work per pair fixed, and counts only eight modular multiplications, their explicit modulus operands and two independently loaded masks with AND per product. Even assigning zero cost to all permutations, alignment and loop overhead gives 16 × (456 + 8 × (8 + 3 + 2 × 6)) = 10,240 gas. These restrictions apply only to the stated arithmetic and operand interface. They leave other representations open.

## Reproduction

From falcon-80, run python3 pair_certificate.py and python3 pair_routes.py. The first checks the dense collision, digit bounds, all 64 ordered index pairs, 131,072 decision combinations and the restricted cost calculation. The second regenerates the three Yul sources and runs 262 local cases per synthetic loop model. Only the pinned compiled-runtime workflow supplies selection evidence.

## Selection

[Completed benchmark at ae28aee](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49294715437/job/151670957183) · [Shared boundary checks](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49294715435) · [Experiment ledger](FALCON-RESEARCH-RESULTS-20261214.json)

| Candidate | Stock gas | Fresh Anvil gas | Bytes | Decision |
|---|---:|---:|---:|---|
| Stride Cycle | 16,564 | 16,564 | 964 | Preserve |
| Direct Route | 16,372 | 16,372 | 960 | Superseded |
| Split Route | 16,564 | 16,564 | 964 | Tie with original control |
| [Joint Decision](falcon-80/joint-decision.yul) | **16,369** | **16,369** | **959** | Select for research |

Direct Route saved the predicted 192 stack gas. Joint Decision saved another three gas at return. The total saving was 195 gas (1.18%) and five bytes. The public profile still assigns 8,325 gas to stack operations. The gap to 9,999 is 6,370 gas. The gap to 3,460 is 12,909 gas.

All three new candidates passed the stock source check, 20 public cases, 37 shared/extended cases and 143 previous concrete cases. Both historical optimized rejections remain in the aggregate job, which concluded failure. Two previous optimized Fold Dot controls exceeded 989 bytes. The selected runtime has no official equivalence or competition approval.

Run python3 check_pair_result.py from this directory to verify the [runtime](pair-runtime.hex), source hashes, 265 local replay cases and 768 additional boundary and guard cases. The supplementary interpreter observed 16,369 gas at maximum. These finite checks do not prove equivalence.

* Runtime SHA-256 `4b1d8a88a294ccf3d4c2a178f160d8049bb04545f27b74628a9f0287209c54e9`
* Source SHA-256 `39cf0197c543038141e216f4f079e5638c0406a41de852e5b0c5bb05d9f4d1a0`
* Witness SHA-256 `e63bec9153592ffca5f77da2c088d5fc06d55825487706d48a36281df57b4875`
