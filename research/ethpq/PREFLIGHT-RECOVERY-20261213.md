# ETHPQ preflight recovery — Agent 698 — 2026-12-13

Research only. Preserve the submitted artifacts and ordinary fail-closed hosted verifier. No claim, spend, third-party code adoption, or production modification.

## GF128: priority 1

- [PR 522](https://github.com/MuncleUscles/pq-ratchets/pull/522), head fe8331b051df, 959 bytes, measured 9,687 gas versus the Dec 12 cutoff 10,140. Runtime SHA-256 8c50b8d36f30bd7d0ad1abff5917545d3e5e689e983a61aed01e216d308c757a.
- [Hosted job](https://github.com/MuncleUscles/pq-ratchets/actions/runs/48997844209/job/150707216665) passed preparation and image pull, failed isolated verification with timeout (not judged), 1,500 s. Protocol pin 8030a9fa4fe3c80fbe6cd536bd959c28cb7e9596. The hosted log has no pair-level diagnosis.
- [Independent proof log](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48850141003/job/150213052960) reports zero residual monomials, 512 residual monomials in a negative control, 12 UNSAT call-domain obligations and 15 UNSAT composed path-pair obligations. Scope: staticcall observable equivalence, not gas or official acceptance.

### Recovery acceptance gates

1. Recover exact source, bytecode and independent proof tooling from the existing research run; do not replace with an older candidate. Record current finalized cutoff and checker/image revisions.
2. In an isolated research checkout, instrument the unmodified pinned verifier to identify the expensive obligation; record path pair, expression size, elapsed time, memory, and result. Preserve unknown/timeout as failure to prove.
3. Review whether the existing compositional polynomial certificate can be expressed in a general, maintainer-supported proof mechanism. Require exact runtime-to-expression linkage, complete caller/path coverage, guard proof and independent validation of each inference. No hash allowlist or forced verdict.
4. In parallel evaluate genuinely different reference-shaped candidate implementations only if the checker can prove them under the ordinary rules and their measured gas beats the current cutoff. Verify source rebuild, corpus and all required gas witnesses. Do not trade correctness for gas.
5. Request another hosted preflight only on a materially improved candidate or relevant official checker revision, following the bot's instructions. No signing before official PASS and fresh eligibility check.

## Falcon: priority 2

- [PR 495](https://github.com/MuncleUscles/pq-ratchets/pull/495): 47,650 gas measured, official SIGKILL without verdict. Keep artifact unchanged.
- [Maintainer discussion](https://github.com/MuncleUscles/pnp.fun/issues/280): eser07's independent 17,300-gas local proposal uses a bounded successful-output partition proof; not a hosted PASS. Review source at [pinned revision](https://github.com/eser07/pq-ratchets/tree/972890c9163da3de97909d6408309c316f8c6551/review/falcon-normalize512).
- New standalone `python research/ethpq/falcon_arithmetic_review.py` executed locally with 36,866 exhaustive scalar reductions, 10,005 packed-product cases, 10,006 word rotations and six threshold boundary cases. Maximum conservative convolution digit bound 4,227,858,432, below 2^32 by 67,108,864. These checks corroborate arithmetic identities only; they do not validate live AST matching, all path guards, EVM semantics or integration. Random tests are not a universal proof.
- Our [existing compositional proposal](https://github.com/pawansatoshi/GenLayer-Agent/blob/89bb261f37ff363c83079766bfbfb97c68d2401a/research/ethpq/FALCON-COMPOSITIONAL-REVIEW.md) remains separate. Review both approaches independently, respecting attribution and any applicable license; do not copy another entrant's implementation or claim their result.
- Maintainer-approved integration must independently prove guards, bytecode linkage, exact term multisets, carry bounds, complete coverage, and preserve stock fallback, including rejected negative controls. Recheck the finalized frontier before any submission.

## Status

No new official verdict, GLP, or claim. This branch adds research evidence and recovery gates only, not a change to either candidate or the hosted checker.
