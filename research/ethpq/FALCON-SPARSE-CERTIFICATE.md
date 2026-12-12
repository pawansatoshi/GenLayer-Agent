# Falcon normalize512: sparse self-convolution evidence

Status: independent candidate-runtime certificate, compiled-reference all-length linkage and scalar bridge passed. Official equivalence and hosted preflight NOT passed. No claim or reward requested.

Target: ethfalcon-normalize512-evm. Prior accepted PR #219: 72,404 gas; latest finalized cutoff observed in the benchmark: 69,404. Candidate: 47,650 gas, 807 bytes (989 cap); pinned solc 0.8.37, Yul optimizer off, runs 200, Prague. Runtime SHA-256: `847d3ffd86ed75d97e296ae9e07f98e3f611011be45c1f78236214d215c6c51b`. Protocol pin: `2721681181c33ead8a4f251b5c167d7055a16a0c`.

## Reproduce

- [Immutable source and generator](https://github.com/pawansatoshi/GenLayer-Agent/tree/3c92b05778d74844a23dba2409f02e273a74cb10/research/ethpq): call `falcon_sparse_square_screen.candidate("triple_shift")` with the package imported as `research.ethpq.falcon_sparse_square_screen`.
- [Measured gas, official corpus 20/20 and stock checker exit -9](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48940202011/job/150523043881). This run did not yield a stock equivalence verdict; exit -9 alone does not establish OOM.
- [Immutable independent certificate and workflow](https://github.com/pawansatoshi/GenLayer-Agent/tree/3c92b05778d74844a23dba2409f02e273a74cb10).
- [Passing independent certificate log](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48942692683/job/150531189895): exact runtime hash, five UNSAT scalar/comparison checks, integer bounds, three candidate paths, 15,056 symbolic steps, 5,216 DAG nodes. The workflow rebuilds the exact bytes and requires exact expression equality after generic commutative/associative and unsigned comparison normalization.

## Mathematical argument

On canonical inputs, each centered magnitude is at most 6144. Guarded radix-65536 lane arithmetic has independent range, subtraction and centering lemmas; invalid h/s1 reverts and invalid s2 returns false, irrespective of the computed norm. Groups of lane indices (0,2,6), (1,3,7), (4,9,11), (5,10,12), (8,13,15), (14) cover every lane once. For each group shift its first lane to zero and mask the selected 13-bit magnitudes. The square of the resulting integer contains diagonal terms at twice each lane offset and cross terms at sums of offsets. Every extracted 26-bit diagonal excludes cross terms and the sum of worst-case lower terms is strictly less than the diagonal's radix position. The proof checks these bounds for every layout, rejecting an equally spaced triple as a negative control. Each diagonal is below 2^26. The 1024-term sum is bounded by 38,654,705,664 and cannot wrap at 256 bits. The independent symbolic executor matches all candidate return/revert expressions to this model, including ABI guard, range aggregation and strict norm threshold.

## Compiled-reference linkage and bridge (2026-12-12)

- [Fixed ABI length reference proof](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48964279453/job/150600387703).
- [All-length reference linkage and scalar bridge](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48978205503/job/150644512344): five length/selector domains, seven paths, 87,033 symbolic steps, ten scalar/comparison UNSAT checks, sparse diagonal bounds. Reference SHA-256 `ee5bf43e8be8b0cb35d748a9b9d5fe4d48fdf477afb30b81e9d52209a3d945ef`. Scope: zero callvalue and lengths below 2^32. Candidate linkage is independently checked in the earlier run.
- [Finalized cutoff audit](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48962934957/job/150596089494): 69,404 gas.
- [Maintainer review request, updated](https://github.com/MuncleUscles/pnp.fun/issues/280#issuecomment-7646585812).

## Limitations and review request

The independent composition is not an enrolled checker or official verdict. The prior stock verifier terminated without a verdict. The live protocol is now pinned to `7d22da03d1a449ffd68c9040ed3092f13fc2ae0b`; comparison against the previous pin showed no ratchet checker changes. A general sound guarded arithmetic/square normalization or supported compositional certificate would need maintainer review. No special-case acceptance, change to observable behavior, or reward exception is requested. The ordinary hosted preflight and finalized acceptance are mandatory. Refresh the live frontier before any PR. Credit remains zero for this candidate.
