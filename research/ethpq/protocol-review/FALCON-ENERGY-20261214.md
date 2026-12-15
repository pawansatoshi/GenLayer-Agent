# Falcon energy experiments · 14 December 2026

This study measures ethfalcon-normalize512-evm on the PR #28 research branch. [Issue 280](https://github.com/MuncleUscles/pnp.fun/issues/280#issuecomment-7660936280) reports local Anvil replay at 17,300 gas and 974 bytes with a separate proof experiment. This is an execution-gas comparison only. We have no independent replay of that runtime or official verdict. The fixed goal remains 3,460 gas and 989 bytes.

## Literature and scope

* [Falcon specification, Algorithm 16](https://falcon-sign.info/falcon.pdf) uses an inclusive squared norm bound. This experiment addresses the pinned normalization kernel only. ABI and malformed inputs follow the pinned Ethereum reference.
* [Dietz and Fisher's SWAR project](https://www.aggregate.org/SWAR/) motivates parallel fields in one register. Here the top bit of each 16-bit lane records overflow into a guard position. If any input already has a high bit, its own OR term preserves failure. Otherwise adding 20479 cannot cross a lane and reaches 32768 exactly at 12289. Range failure in h or s takes precedence over invalid b or excess energy.
* [Harvey, Faster polynomial multiplication via multipoint Kronecker substitution](https://arxiv.org/abs/0712.4046) develops integer encodings of polynomial products. Our kernels need only selected coefficients. Multiple evaluations and interpolation have no clear benefit when the relevant digits already fit one EVM word. We instead tested sharing permutations and carrying out fewer horizontal reductions.

## Exact identities

For valid h,s, the biased difference h+12289-s is in [1,24577]. Subtract 12289 once if at least 12289. For residue u, the high bit of u+26623 indicates u>6144. With that flag set the magnitude is (32767 XOR u)-20478, otherwise u. This gives magnitudes at most 6144 with no borrow.

Tree, Inline and Stream use the Wide-Column partition. For base B=2^32 the three exponent sets are {0,1}, {0,1,3}, {0,2,3}. None has a nonconstant three-term arithmetic progression. In each square only diagonal terms reach twice an occupied exponent. Their translations by 0, 4 and 8 **16-bit lanes**, with a second copy one lane later, cover all 16 positions exactly once. Each digit in four added squares has at most 12 products, even before projection. Truncating above bit 255 does not affect the lower digits. The selected digits are 64 bits apart. Tree balances the additions, Inline eliminates internal calls and shares constants, Stream squares each operand immediately to shorten its lifetime.

Affine uses y=u+6144-12289*[u>6144]. Even for y=12288, 12*12288² < 2^32 and 1024*12288² < 2^64. Pair sums are at most 24576. Split even and odd lanes into 32-bit fields before summing, so even the horizontal linear total is at most 12582912. The final result is sum(y²)+38654705664-12288*sum(y). The affine offset is exact. It requires a second accumulator.

Dual Dot reverses eight 32-bit pairs once per word, then splits both operands by parity. Within either parity, digit seven of the product pairs index i only with itself. Across both words and both parities any digit has at most 32 products, bounded by 1207959552. Thus lower digits cannot carry into digit seven. The full sum fits 36 bits. This differs from reversing four separate vectors in dot.yul.

## Reproduction

Run python3 energy-check.py and python3 dual-check.py in falcon-80. The first checks all 24,577 signed differences and 512 full norms. The second checks 20,000 blocks including maximum and single-lane cases. These arithmetic checks passed locally. For runtime measurements use the existing [pinned workflow](../../../.github/workflows/falcon-80-research.yml). The benchmark list is additive. Each recorded measured row requires the stock source and opcode checks, 20 public cases, 37 shared/extended cases, 143 earlier cases and stock witness gas equal to independent Anvil/revm replay. Counts are per suite and may overlap. The historical optimized rejects keep the aggregate job red. No equivalence verdict follows from these measurements.

### Cyclic correlation and a straight-line control

The two low swap stages send digit i to i XOR 3, equal to 3-i modulo 8. In the ring modulo B^8-1, digit three of the cyclic convolution therefore contains the dot product. The high half of each 32-bit pair contributes an extra factor 2^16 from each operand. Its dot lands one digit later, so shift that product right by 32 before addition. The discarded digit cannot contribute to digit three. Each cyclic coefficient is at most 8*6144² per parity and the combined bound is 32*6144² < B-1. There is neither wraparound carry nor ambiguity with the modulus as a representation of zero. cyclic-check.py checks 20,000 blocks independently. Straight Dot inlines the ordinary reversal as a control. Cyclic Dot trades the final half-swap and some shifts for four MULMODs and a projection.

### Restricted cost floor

In the inline kernels that retain the explicit guard and magnitude schedule, each block uses three data loads, three biased range additions, six ORs, a biased difference and reduction (two initial operations, then ADD, AND, SHR, MUL and SUB), and two magnitude conversions (ADD, AND, SHR, MUL, XOR, AND, SUB each). Even at three gas per operation plus the extra two for each MUL, this schedule costs 105 per block before addressing, stack movement or norm evaluation. The four-product versions require at least another 20 per block for products alone. That is 4,000 across 32 blocks, already above 3,460. This is a count for these explicit operations only. A fused guard, different encoding or different norm algorithm need not obey it. It is not an impossibility theorem.

### Bounds on reuse and final scheduling experiment

ring-search.py enumerates cyclic subsets with no off-diagonal term in a selected square digit. For ring lengths 5 through 9 the maxima are 2, 2, 3, 3 and 4. At length 8, none of 16 partitions into two triples and a pair lets both triples have the same projected diagonal set. Length 9 needs repacking. Nine unchanged 32-bit digits occupy 288 bits. These restrictions only apply to this direct cyclic layout.

The Local schedules trade literal bytes for shorter stack lifetimes, defer the b load until the first magnitude is ready and, for the dot kernels, finish the first product before the second input. Local Stream consumes two squares early. The OR accumulators remain distinct and no data-dependent exit was added. All bounds above remain unchanged.

### Running sums and literal masks

After Local Stream overtook the dot kernels, schedule.py generated a two-factor comparison against that control. Chain consumes the third square before computing the fourth. Literal repeats the three sparse masks at each use, trading approximately 102 extra literal bytes against 196 available. Literal Chain combines both. Addition is associative modulo 2^256 and every individual projected digit is bounded as above. The projection remains after all four squares. Changing operand ordering and mask lifetime has no effect on the guard or the mathematical result.

## Results

[Completed benchmark](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49253174667/job/151528113068) · [ledger with per-runtime hashes, regressions and job links](FALCON-RESEARCH-RESULTS-20261214.json)

| Variant | Execution gas | Bytes | Decision |
|---|---:|---:|---|
| wide_column_norm | 27263 | 831 | preserved |
| merged_column | 27327 | 819 | preserved |
| chunked_column | 28727 | 857 | preserved |
| tree_energy | 27103 | 828 | preserved |
| affine_energy | 28201 | 922 | preserved |
| inline_energy | 23551 | 682 | preserved |
| stream_energy | 23071 | 677 | preserved |
| dual_dot | 24753 | 590 | preserved |
| straight_dot | 22545 | 622 | preserved |
| cyclic_dot | 22705 | 625 | preserved |
| local_stream_energy | 21919 | 793 | preserved |
| local_straight_dot | 22161 | 748 | preserved |
| local_cyclic_dot | 22417 | 746 | preserved |
| chain | 21919 | 793 | preserved |
| literal | 21535 | 849 | selected |
| literal_chain | 21631 | 850 | preserved |

The best research result is [literal](falcon-80/literal.yul) at 21,535 gas and 849 bytes. This saves 5,728 gas (21.010%) versus Wide-Column, 37.864% versus Sparse Diagonals and 54.806% versus the original. The remaining gap is 4,235 to match the reported comparison and 18,075 to reach 3,460 (83.933% of current cost). See the ledger for strict milestone comparisons.

* Source SHA-256 `a21f3ad67a2f1812131e62a0b141c09c52f094e70e8479f6c09f4af225b7cb97`
* Runtime SHA-256 `a735a793739effa8c5e6adc591d825b617901b54da4bccdd77f1e376f99fb045`
* Witness calldata SHA-256 `49f7db652b39cd2788c41939583641139db6d0bfacc5c94d1d71a2a3b804aa2d`

On the public profile, stack operations account for 10,823 gas and control flow for 671. Removing both arithmetically leaves 10,038 gas in those categories that remain, excluding any dynamic costs. This illustrates the scale of redesign required. Within the tested families there is no supported path to 3,460. The search does not exclude a different algorithm.

Run python3 check_energy_inputs.py from this directory to repeat the independent guard and centering checks. It passed 1,048,576 lane checks, 24,577 differences, 20,000 mixed blocks and 648 decision combinations. These are additional model checks. The official equivalence decision remains separate. The original Wide-Column source is unchanged.

Literal reduced stack cost by 384 gas relative to Local Stream while every other profiled category stayed constant. Chain tied the control and combining the changes gave back 96 gas. The shared boundary and non-transactional jobs passed at the measured revision. The two historical rejects were baseline_optimized and dot_optimized. A formal equivalence result is still outstanding. No candidate was sent upstream.
