# Falcon performance decision — 2026-12-14

Evidence: [completed benchmark](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49211083375/job/151390803164), head a3597d65ff1c7c0c48f5936fa4fae1b2f376dfa7.

| Variant | Witnessed execution gas | Runtime bytes | Decision |
|---|---:|---:|---|
| Existing sparse diagonals | 34,658 | 893 | Retain |
| Reversed dot | 41,826 | 719 | Reject: higher cost |
| Paired layout | 35,042 | 827 | Reject: higher cost |
| Paired layout 2 | 35,042 | 851 | Reject: higher cost |
| Optimized baseline | Not measured | 903 | Rejected by unchanged checker |
| Optimized dot | Not measured | 1,063 | Rejected by unchanged checker; byte cap exceeded |

The two optimized variants were rejected by the checker disassembler for a forbidden opcode. Do not bypass this restriction. Each measured variant passed the finite regression suite and matched the stock gas witness in the local independent EVM engine. These are not official equivalence results. The overall CI failed because it correctly retained the rejected variants as failures.

The 80% target of 6,931 gas is not demonstrated. Further arbitrary regrouping is not justified by these results. Smaller bytecode or fewer multiplications do not imply smaller total execution gas. The new passive diagnostic records instruction frequency and static gas by category on one public concrete input and cross-checks the unmodified interpreter result against Anvil/revm. It does not alter the verifier or establish proof. Profile results are pending at the time of writing.

Retain the original 34,658-gas research runtime as the best measured candidate. Do not promote a new artifact solely because a profiling or scalar experiment looks promising. Prioritize evidence-based evaluation of overhead and independent correctness; keep the reference, official submission, acceptance mechanism and all safeguards unchanged.

Official [Falcon PR #495](https://github.com/MuncleUscles/pq-ratchets/pull/495) is open and unmerged at 59f54dbf3fd4eff0b449f3db9de8861a16e370c5. No later hosted acceptance or maintainer response was observed in the retrieved discussion. No upstream submission, claim, checker change, or transaction was made.
