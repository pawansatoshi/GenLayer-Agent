# Codex assignment — Falcon performance research, 14 December 2026

## Mission

Act as a principal computational mathematician and cryptographic software performance engineer. Continue the existing research PR #28. Owner correction: the stretch goal is a verified Falcon research runtime with at least 80% lower execution gas than the independently reported competitor benchmark of 17,300 gas, i.e. **3,460 gas or less**, within the 989-byte cap. The previous 6,931 target is only an intermediate milestone. Revalidate the competitor measurement convention; do not claim official competitor approval. Read [the new architecture and executed scalar checks](FALCON-COMPETITOR-3460-ARCHITECTURE-20261214.md) and continue from the measured 31,234-gas / 772-byte Complement-Guard frontier. The target is today, 14 December 2026, 23:59 IST (18:29 UTC), within available execution time and existing free resource limits. Do not promise that the target is achievable or confuse local research with official acceptance. A deadline is a prioritization constraint, not permission to change correctness or verification rules.

## Required expertise and tools

Apply finite-field and modular arithmetic, integer polynomial identities, numerical bounds, packed integer arithmetic, combinatorial optimization, algorithms and complexity, EVM/Prague instruction economics, compiler engineering, bytecode analysis, reproducible scientific experimentation, statistical reasoning, regression testing, and independent formal-methods review. Use tools actually available in the Codex environment: Git/GitHub, Python standard library and unittest, pinned solc 0.8.37, existing Docker image, pinned public reference, Anvil/revm, unchanged stock concrete interpreter and stock gas measurement, existing CI and research artifacts. Use Z3 only for legitimate mathematical checking with explicit assumptions and fail-closed treatment of unknown/timeout; do not modify or replace the official verifier or its proof tactics. If a tool or environment is unavailable, record that constraint and use an authorized equivalent or stop that experiment. Do not install arbitrary untrusted dependencies or expose credentials.

## Start here — do not restart

- Research PR: https://github.com/pawansatoshi/GenLayer-Agent/pull/28
- Research branch: research/ethpq-preflight-review-20261213. Read the current head; latest measured frontier ledger: [FALCON-RESEARCH-RESULTS-20261214.json](FALCON-RESEARCH-RESULTS-20261214.json).
- Official Falcon submission #495: https://github.com/MuncleUscles/pq-ratchets/pull/495 (original submission unchanged; hosted SIGKILL, no verdict).
- Existing benchmark: research/ethpq/protocol-review/falcon-80/benchmark.py
- Existing profiling: research/ethpq/protocol-review/falcon-80/profile_cost.py
- Independent review: research/ethpq/protocol-review/INDEPENDENT-AUDIT-CLOSEOUT-20261214.md
- Baseline and feasibility: research/ethpq/audit/diagonals.yul and research/ethpq/protocol-review/FALCON-80-PERCENT-FEASIBILITY-20261214.md
- Latest completed performance evidence: https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49213620419/job/151398867130
- Completed Fused-Geometry experiment: https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49212861983 ; 33,922 gas / 815 bytes. Subsequent Complement-Magnitude 32,962 / 809 and Complement-Guard 31,234 / 772 measured in the latest completed evidence above. Historical rejected variants remain rejected.
- Competitor research figures are comparison only, not official approvals; do not copy implementations.

Measured historical results: original 47,650 gas; sparse diagonals 34,658 gas/893 bytes; reversed-dot 41,826 gas/719 bytes; two alternate sparse layouts each 35,042 gas; Fused-Pair 34,210 gas/955 bytes, SHA-256 ebb20712e0a2e65454ec65bfd798ff82fac3c7a835372dcf97215a28ae200238. Optimized compiler variants were rejected by the stock checker for forbidden opcode; one also exceeds byte cap. Do not attempt to circumvent these restrictions. Baseline profiling on a single public input attributes 16,312 gas to stack operations and 4,703 to control flow; multiplication is only 2,560 gas. The present six-group direct-square geometry is already minimal under its specific assumptions. Do not repeat these unsuccessful directions without a genuinely new hypothesis.

## Research execution cycle (bounded, offline, non-adversarial)

1. Inspect the latest completed artifacts and validate provenance, exact runtime/source identity, reference behavior and measurement convention. Select the best measured eligible research candidate.
2. Develop an original mathematical hypothesis based on measured cost and proven bounds. Prioritize reducing total execution overhead rather than source length or multiplication count in isolation. Estimate benefits and byte budget before spending CI resources. Use independent scalar experiments and exact arithmetic checks to reject unsound hypotheses early.
3. Implement a research-only variant in the existing branch without modifying accepted baselines, production code, the reference, or any checker component. Preserve licensing and attribution.
4. Compile under the pinned toolchain. Reject forbidden instructions and byte-cap violations. Run the existing public, boundary and differential regression suites against the unchanged reference; cross-check the independent scalar oracle and both concrete engines where available. Require preserved ABI, canonical coefficient range semantics, inclusive norm comparison, and false-versus-revert behavior. Do not relax a failed test, specialize to test cases, or treat finite regression as equivalence.
5. Record actual stock worst-case gas measurement and independent EVM witness agreement, runtime SHA-256, bytes, test counts, limitations and links. Reject regressions and failed or inconclusive experiments. Preserve the best verified candidate separately.
6. Update a concise experiment ledger with hypothesis, actual result, decision and next justified hypothesis. Repeat while productive within the authorized offline research scope, session deadline and free resource budget. Do not stop at a plan or a queued job if the tools and session permit completing the current experiment. Do not spin indefinitely or repeat equivalent failed experiments. Stop on quota exhaustion, deadline, absence of a justified new hypothesis, or a required external approval. Save partial results before stopping.

## Success criteria and release boundary

A research target is reached only if the actual measured runtime is at most 3,460 execution gas, at most 989 bytes, has matching source and bytecode, passes all required unchanged regression checks and has an independently replayed stock gas witness. A separately verified official equivalence verdict and finalized acceptance are required for competition success. Do not call a target achieved if only a mathematical estimate, sample measurement, queued CI run or local regression exists. Retain the best actual result even if the stretch goal is missed.

Only public, local/disposable, non-adversarial performance and correctness research is authorized. No third-party exploitation, attempts to defeat the verifier, proof/checker changes, test manipulation, unauthorized hosted reruns, upstream PR updates, signing, payments, claims, wallet actions, production changes or new credentials. Do not submit any new candidate or claim rewards without separate owner authorization and official verification. Keep GF128 #522 and all historical evidence intact. Official acceptance depends on the maintainers and cannot be guaranteed today.

## Deliverable before session ends

Commit the actual research artifacts, evidence ledger and a concise results report to the existing research branch. Provide exact GitHub commit/PR and completed CI links, prior and new gas, reduction relative to 34,658 and 47,650, runtime bytes, hash, concrete regression counts, status of the 17,300, 6,931 intermediate, and 3,460 final targets, and unresolved verification dependencies. If unable to achieve the target, state the strongest measured result and precisely why further progress is blocked. Never invent test results. The assignment is not complete merely because an experiment was queued.
