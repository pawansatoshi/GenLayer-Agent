# Falcon 3460 — competitor-relative research architecture (14 December 2026)

## Owner-corrected objective

The comparison anchor is the independently reported competitor research result of 17,300 execution gas, not our original submission. The fixed stretch target is floor(17,300 * 0.20) = **3,460 execution gas or less**, with a 989-byte maximum. Revalidate that the comparison uses the same target and execution-gas convention; do not assert official acceptance of the competitor. Do not move the fixed target upward if an updated competitor figure is higher; report any stricter target separately. Current measured frontier: Complement-Guard, 31,234 gas / 772 bytes, runtime SHA-256 a532f03570cd0274d7f510bb68d7fd2c60eb9d9e18ef51f6b4ef8c1c9ef21cd6. Required additional reduction: 88.9223%. Prior 6,931 target is an intermediate milestone only. No proof of feasibility exists.

Preserve the current frontier and use PR #28 branch research/ethpq-preflight-review-20261213. Evidence: https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49213620419/job/151398867130 ; ledger FALCON-RESEARCH-RESULTS-20261214.json. Both new variants passed finite regressions and stock witness replay; overall job failed on previously rejected optimized variants. Official Falcon #495 remains without equivalence verdict.

## Cost envelope (not a measurement)

32 blocks each handle 16 lanes of each of three input words and 32 norm terms. An average of 108.125 gas per block including all shared overhead is the entire stretch budget. At least 96 calldata word loads cost 288 gas in the current reading model, excluding addresses. The measured current profile has 15,384 stack, 8,862 other arithmetic/logic, 4,127 control, 2,560 multiplication/modular, 301 remaining gas. Even removing every measured stack/control operation leaves 11,723 gas on that profiled input. This is a decomposition of one implementation, not a universal lower bound.

Illustrative budget allocation only: input loads/addressing 450, range/centering 650, exact norm core 1,250, stack/control/accumulation 950, ABI/return 160 = 3,460. Treat these as aggressive design constraints, not expected costs. Require actual compiled instruction counts and measured gas. A candidate exceeding the envelope may still advance an intermediate milestone.

## Architecture A — direct signed centered difference, fused with norm

For canonical h,s in [0,12288], let t=h-s. Then c(t)=t-q if t>6144, t+q if t<-6144, otherwise t. For b use c(b). The exact norm is sum(c(h-s)^2+c(b)^2). Unlike the current normalize-mod-q then magnitude pipeline, this permits direct signed centering and an energy core without an explicit absolute-value conversion. Preserve all invalid input behavior separately: invalid h/s must revert even if norm or b already fails; invalid b returns false for otherwise canonical h/s. ABI and threshold remain unchanged.

Explore lane-bias or signed encoding with exact no-carry/no-borrow proofs, fused guard/centering on canonical words, and integration into an independent norm core. Reject candidates that silently accept invalid data or change outcomes. Benchmark guard/center alone for attribution and the full runtime for eligibility.

## Architecture B — exact affine energy with fewer transformations

Let x be a centered coefficient and y=x+6144, so y is in [0,12288]. For n lanes,
sum(x^2)=sum(y^2)-12288*sum(y)+n*6144^2.
For 16 lanes, sum(y^2)<=2,415,919,104<2^32; for 32 lanes this bound exceeds 2^32, so a naive fused 32-lane digit is invalid. For 32 centered squares the bound is 1,207,959,552, and the complete norm is at most 38,654,705,664<2^36. Use exact integer arithmetic, independent guard checking and proved bounds; do not truncate intermediate signed quantities. This formulation is a research direction to remove separate magnitude handling and amortize affine corrections, not a claim that it is cheaper.

Search original packed dot-product or bilinear layouts with explicitly bounded convolution cross terms, data movement and digit carries. The previous reversed-dot implementation was slower and six-group direct-square search exhausted its stated model; do not repeat either unchanged. A new candidate must demonstrate a cheaper full compiled instruction schedule, not just fewer multiplications. Compare signed/bias representation costs against the 31,234-gas control before allocating further CI.

## Architecture C — whole-program cost co-design

After selecting a mathematically justified kernel, synthesize stack schedules, combine common computations and evaluate loop granularity using the approved compiler and opcode rules. Count every push, swap, jump, mask and memory operation; enforce code size. Optimize the complete path, not a handpicked norm-only microbenchmark. Use a bounded search over legitimate source-level implementations; do not alter or circumvent compiler/validator restrictions. Do not copy competitor code. A fast rejection path is not a worst-case solution: valid boundary and low-norm inputs must still compute exactly.

## Executed scalar sanity experiment (not EVM gas or equivalence)

24577 signed differences exhaustive, 12289 canonical residues exhaustive, 20000 deterministic 16-lane affine checks (including boundary blocks) passed in the current session. Total 56866. Reproduction (Node.js, no dependencies):

```js
const q=12289,h=6144,center=x=>x>h?x-q:x< -h?x+q:x;
const oracle=x=>{const a=((x%q)+q)%q;return Math.min(a,q-a)**2};
for(let t=-(q-1);t<=q-1;t++) if(center(t)**2!==oracle(t))throw Error("difference");
for(let x=0;x<q;x++)if(center(x)**2!==oracle(x))throw Error("residue");
let seed=0x3460;function rng(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed}
for(let i=0;i<20000;i++){
  const xs=Array.from({length:16},(_,j)=>i<4?[-6144,6144,0,(-1)**j*6144][i]:center((rng()%q)-(rng()%q)));
  const ys=xs.map(x=>x+h);
  const direct=xs.reduce((s,x)=>s+x*x,0),affine=ys.reduce((s,y)=>s+y*y-2*h*y+h*h,0);
  if(direct!==affine||ys.reduce((s,y)=>s+y*y,0)>=2**32)throw Error("affine");
}
console.log("56866 scalar cases passed");
```

## Execution gates

Prioritize measured milestones: <30,000, <17,300, <=10,000, <=6,931, <=3,460. Milestones are not claims. For each original candidate: derive exact identity and bounds; implement research-only source; compile with pinned toolchain; enforce stock allowed opcodes and 989-byte limit; run unchanged public, boundary and differential regressions against pinned reference; replay actual stock worst-case gas witness independently; record source/runtime hash and size. Formal equivalence is a separate requirement. Keep faster candidates only with complete evidence, and preserve the best previous one. No test manipulation, proof/checker changes, upstream updates, hosted official reruns, wallet actions, payments or claims. Stop on quota, deadline or lack of justified hypothesis; report blockers and do not fabricate gas.

Codex: act as computational mathematician, cryptographic correctness reviewer, EVM/compiler performance engineer and reproducibility engineer. Execute bounded research cycles, not repeated planning; preserve rejected hypotheses and measured results. Deadline remains 14 December 2026, 23:59 IST subject to available free resources. No guaranteed target or approval.
