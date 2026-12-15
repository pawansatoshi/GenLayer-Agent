# Falcon normalize512 research finalist · 14 December 2026

Freeze **Complement Pair** at **14,338 worst-case execution gas and 945 runtime bytes** for equivalence review. This is an unsigned local research package. No official acceptance, hosted rerun, claim or competition submission is implied.

[Artifact](complement-pair.json) · [Source](../falcon-80/complement-pair.yul) · [Benchmark](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49337935936/job/151825014051) · [Bounds and decision](../FALCON-COMPLEMENT-PAIR-20261214.md) · [Ledger](../FALCON-RESEARCH-RESULTS-20261214.json)

The artifact embeds the exact source, compiler settings and runtime from the measured revision. Its SHA-256 is `5c174c12f234b705df4368315d2169f27513a6d6eba1ea245ebd691640413e7b`. Run `python3 verify.py` here to check its identity and the recorded measurement. Run `python3 ../check_complement_result.py` for local replay. The pinned research job measured the stock gas witness and independently replayed it in Anvil. The candidate passed 200 regression and 1,033 supplemental cases. The aggregate job failed on two historical opcode rejections. Finite checks leave full equivalence unresolved.

## Public comparison

Only the centered L2 normalization and range target `ethfalcon-normalize512-evm` is comparable. Figures are execution gas units. These exclude transaction fees and unrelated Falcon kernels.

| Evidence on 14 December | Gas | Status |
|---|---:|---|
| [ETHPQ research table](https://ethpq.org/research/) and [PR #219](https://github.com/MuncleUscles/pq-ratchets/pull/219) | 72,404 | Published credited best |
| [Solver discussion](https://github.com/MuncleUscles/pnp.fun/issues/280#issuecomment-7660936280) | 17,300 | Reported research replay |
| [PR #538](https://github.com/MuncleUscles/pq-ratchets/pull/538) | 16,508 | Open proposal disclosing a checker extension |
| Complement Pair | 14,338 | Research finalist only |

The GitHub search for normalize512 returned 180 distinct open and closed PR hits in pq-ratchets across three creation-date windows (through Dec 9, Dec 10–12, Dec 13 onward). The scan covered titles and descriptions plus supplementary name, selector and protocol searches. Some hits concern other targets or omit gas figures. It did not replay every candidate or cover all comments, forks or private results. No lower comparable public measurement was found in that review.

## Eligibility and release decision

The [published target rules](https://github.com/MuncleUscles/pq-ratchets/blob/HEAD/README.md#ethfalcon-normalize512-evm) specify at least 4,000 gas, a minimum improvement of 3,000, and at most 989 bytes. A 3,460-gas research result would fall outside that range. At 72,404 the maximum eligible new result is 69,404. The finalist needs a live best of at least 17,338 at registration and finalization. If 16,508 is credited first, the cutoff becomes 13,508 and this candidate misses by 830. Recheck the live ledger and current checker before any release.

Prioritize the unchanged stock equivalence gate over further marginal speed work.

## Hosted preflight · 14 December 2026

[Official PR #495](https://github.com/MuncleUscles/pq-ratchets/pull/495) now carries [revision 1f3674e](https://github.com/pawansatoshi/pq-ratchets/commit/1f3674eebdfcfea568bd0108f6db32e172d9742d), which replaced the previous 47,650-gas revision. The two added files were verified after publication. The raw artifact SHA-256 matches this package. The current client accepted the static record and shape. The protocol pin moved to 93453dc4681cf70f8fb83032771a85e4643129d1. A Git comparison with the research pin found no changes in ratchet/ or scripts/verify_ratchet.py.

The [unsigned request](https://github.com/MuncleUscles/pq-ratchets/pull/495#issuecomment-7707465851) triggered [run #2665](https://github.com/MuncleUscles/pq-ratchets/actions/runs/49345183375/job/151850953157). The [official bot](https://github.com/MuncleUscles/pq-ratchets/pull/495#issuecomment-7652451368) reported failure after 251 of 1,560 seconds on this exact revision. The isolated checker received SIGKILL without a result. No counterexample or cause appears in the log. The 14,338 figure remains a research measurement. There is no official equivalence verdict, accepted gas score or signed claim. Studio gas spent was zero.

Preserve this revision for diagnosis. A useful next check is a resource-monitored reproduction of the unchanged pinned verifier to establish the failing stage before any further hosted request.
