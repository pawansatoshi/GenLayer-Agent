# ETHPQ independent audit closeout — 14 December 2026

Scope: complete the evidence review requested in [issue #39](https://github.com/pawansatoshi/GenLayer-Agent/issues/39). This is a research documentation closeout, not an official verifier verdict or reward claim. Reviewed committed evidence at [26cbb2d](https://github.com/pawansatoshi/GenLayer-Agent/commit/26cbb2de0a7c088e3b7f227043c564fd55567591). No new execution is represented as having occurred during this closeout.

## Verified records and counting

| Item | Evidence-backed result |
|---|---|
| Falcon shared boundary harness | 10 distinct completed inputs per runtime; reference and candidate outcomes match; four unittest methods pass |
| Missing-case negative control | Removing one case leaves four methods green but triggers the new coverage assertion |
| Independent Falcon batches | 10 attributed shared cases + 27 extended cases = 37 |
| Independent GF128 batches | 47 extended cases |
| Total independently archived two-engine batch entries | 84 entries × 2 runtime roles × 2 engines = 336 executions |
| Prior differential oracle comparisons | Falcon 143; GF128 161 (separate scalar expectation checks, not additional two-engine executions in this report) |
| Scalar checks | 65,536 range flags, 12,289 magnitudes, 24,577 differences, 16,384 GF128 basis-pair comparisons |

Sources: [review.json](independent/evidence/review.json), [negative control](independent/evidence/missing-case.txt), [shared replay](independent/evidence/shared.txt), [review source](independent/review.py), [completed CI](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49206577477/job/151376249616), timestamp 2026-12-14T03:37:28Z. The shared corpus originates from [eser07](https://github.com/MuncleUscles/pnp.fun/issues/280#issuecomment-7679280565). The Codex session reported 126 entries and 504 executions; the archived report explicitly enumerates only 84 entries and 336 executions. The larger count is not independently substantiated by this archive and is not claimed here. The shared harness and independent batches overlap; their counts must not be added as unique test coverage.

## Candidate and official status

| Item | GF128 | Falcon |
|---|---:|---:|
| Original submitted gas (historical local witness) | 9,687 | 47,650 |
| Improved research gas (historical local witness) | 9,129 | 34,658 |
| Improved runtime size | 743 | 893 |
| Last recorded finalized best | 11,740 | 72,404 |
| Last recorded qualifying cutoff | 10,140 | 69,404 |
| Last recorded byte cap | 2,048 | 989 |
| Official submission status | Open | Open |
| Hosted verdict | Timeout, not judged | SIGKILL, no result |
| Official acceptance and GLP credit | Not verified | Not verified |

The [finalized frontier snapshot](independent/evidence/frontier.json) is timestamped 2026-12-14T03:28:12–13Z (not a fresh chain query by this closeout). The research metrics meet the numerical limits in that snapshot; this does not establish eligibility, finalized acceptance or entitlement to a reward. The improved research artifacts are not the submitted upstream heads.

Exact research runtime SHA-256:
- GF128: 27d86d57cefc9de19a9c8b517d11e463ae965113eb023dd832be2e65e7210128.
- Falcon: b7a4c50d224a30eeef5d3a55336e3acb2f65efca65f0594fcdacaa96bb3090d0.

Current upstream submission heads independently retrieved during closeout: [GF128 #522](https://github.com/MuncleUscles/pq-ratchets/pull/522) fe8331b051dfc1b027136e5e1410af9c7b9e707c; [Falcon #495](https://github.com/MuncleUscles/pq-ratchets/pull/495) 59f54dbf3fd4eff0b449f3db9de8861a16e370c5. Both open and unmerged. Original hosted evidence: [GF128 timeout after 1,500 s](https://github.com/MuncleUscles/pq-ratchets/pull/522#issuecomment-7663718627), [Falcon killed after 189 s](https://github.com/MuncleUscles/pq-ratchets/pull/495#issuecomment-7652451368). Neither log establishes the root cause of failure. Previous experimental proposed-checker runs remain separate from these hosted verdicts.

## Protocol and review status

Observed platform head: [2dd32dd](https://github.com/MuncleUscles/pnp.fun/commit/2dd32dd45db9bf08dc7a6317624b3c3494e84800). The [six-commit comparison](https://github.com/MuncleUscles/pnp.fun/compare/e204198e7189fc48569d4cdd5b3ca55501d00057...2dd32dd45db9bf08dc7a6317624b3c3494e84800) lists queue/worker, public register and test changes, with no ratchet checker files changed in the returned comparison. This does not establish enrollment or a new hosted verdict. Enrollment and Portal credit were not independently verified in this closeout.

Latest retrieved comments in [GF128 #284](https://github.com/MuncleUscles/pnp.fun/issues/284) and [Falcon #280](https://github.com/MuncleUscles/pnp.fun/issues/280) contain our existing evidence and eser07's tests-only cross-review; no newer maintainer approval was identified. eser07's report is independent researcher evidence, not official approval.

## Maintainer-facing draft (owner review, not posted)

Thank you for the review discussion and to eser07 for sharing the attributed regression corpus. We independently reproduced the ten shared cases against the pinned reference and our exact Falcon research runtime, and strengthened the harness to require ten distinct completed inputs on each runtime. A deliberately omitted case is now detected. Our archived independent audit also records 84 batch entries across both targets, with the reference and candidate each checked in two engines (336 executions), plus separate scalar comparisons. These are bounded correctness observations, not an equivalence verdict. The original GF128 hosted timeout and Falcon SIGKILL remain unresolved. We welcome normal maintainer review of the evidence and guidance on the official verification process; we are not requesting a waiver, a relaxed checker, or credit based on local testing.

Evidence: [research PR #28](https://github.com/pawansatoshi/GenLayer-Agent/pull/28), [independent report data](https://github.com/pawansatoshi/GenLayer-Agent/blob/26cbb2de0a7c088e3b7f227043c564fd55567591/research/ethpq/protocol-review/independent/evidence/review.json), [shared regression CI](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49206577477/job/151376249616).

## Remaining dependencies

Normal maintainer review, official enrollment/verification and finalized acceptance records are outstanding. Recheck the frontier and applicable reward eligibility from official sources before treating either candidate as qualifying. Do not claim 600 GLP as earned. No changes to upstream submissions, checker code, proof tactics, hosted runs, wallets, or claims were made in this documentation closeout.
