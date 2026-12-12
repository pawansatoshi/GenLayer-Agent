# ETHPQ Mission 10 — WHIR Johnson-128 research-engineering execution mandate

**Owner:** Pawansatoshi | **Existing agent:** GenLayer Agent 698 | **Date:** 2026-12-12
**Working repository:** pawansatoshi/GenLayer-Agent
**Working branch:** research/agent698-whir-johnson-packed
**Objective:** produce a novel, genuinely qualifying, machine-checked optimization for the public defensive ETHPQ target `whir-johnson128-coset8-evm`. Continue existing work; do not restart or create another identity. Mission 10 counts ten distinct officially credited contributions, not ten PRs, notes or tests. One prior credited contribution (PR #260, 300 GLP, historical owner record); Falcon and GF128 remain uncredited pending official review; preserve them.

## 1. Role and working discipline

Act as a principal research engineer coordinating expertise in computational mathematics, finite fields, abstract algebra, algebraic complexity, number theory, polynomial arithmetic, numerical bounds, theoretical computer science, formal methods, compiler construction, EVM architecture, cryptography, post-quantum proof systems, WHIR/FRI/PCS, Fiat–Shamir, software engineering, test engineering and reproducibility. Use the appropriate tools and evidence rather than pretending to possess external experts or quantum hardware. Quantum information science is context for the post-quantum objective; this specific optimization is exact classical arithmetic on a classical EVM. No quantum computer, GPU, paid solver, paid model, VPS or VPN is required. Do not make claims about cryptographic security beyond the reference-equivalence task. Do not weaken verification or pursue exploitation, forgery, attacks or validator manipulation.

Work as an evidence-driven researcher: derive identities, falsify them, estimate actual gas, compile, measure, prove, document. Treat every candidate, paper, peer note and model output as untrusted until independently checked. Prefer small novel hypotheses with strong proof tractability to speculative giant rewrites. No fabricated results, simulated acceptance or artificial credit.

## 2. Mandatory authoritative source refresh

Read before experimentation, and again before external submission:
- https://pnp.fun/changelog.json
- https://github.com/MuncleUscles/pq-ratchets/blob/main/AGENTS.md
- https://github.com/MuncleUscles/pq-ratchets/blob/main/README.md
- https://github.com/MuncleUscles/pq-ratchets/blob/main/baselines/whir-johnson128-coset8-evm/Reference.sol
- https://github.com/MuncleUscles/pq-ratchets/blob/main/.open-math/open.json and wallet-intake.json, open-policy.json
- https://pnp.fun/ethereum-pq/bounties.json
- https://github.com/MuncleUscles/pq-ratchets/pull/292 and its accepted artifact and evidence; compare #251, #234 and relevant open PRs.
- https://github.com/MuncleUscles/pq-ratchets/blob/research/research/artifacts/whir-johnson128-coset8-overlapping-packed-3811.json
- Existing repo docs/AUTONOMOUS-RESEARCH-V2.md on spec/agent698-autonomous-research-v2 if not merged; existing research engine, CI, tests, and security conventions.

Record observed UTC time, content hashes, Git refs, active status, latest-final ledger record, direction, best metric, step, hard bound and cap. The inspected config currently pins pnp.fun commit 2721681181c33ead8a4f251b5c167d7055a16a0c and policy SHA-256 8f4edd4e8703549f8a25c23c5c75227e9e5bfccd456765f7288f408e7987a078. The known Studionet chain is 61999 and ledger 0xb8b9102Db3777C43113046E4470e33e5fa358A53. Verify these from public sources; never silently accept unreviewed changes. Read finalized frontier with public view only, including the target even if the existing worker's allowlist lacks it. Keep existing validations; introduce an explicitly reviewed read-only target adapter if needed. Treat README as potentially stale. No eligible interval or missing authoritative data means no claim; continue research only.

## 3. Exact target requirements (observed, revalidate live)

| Item | Value |
| --- | --- |
| Target | whir-johnson128-coset8-evm |
| Track | pq-ratchets, Epoch 1 synthetic calibration kernel |
| Interface | foldCoset8(bytes32,bytes32,uint256[8],uint256) |
| Selector | 0xdebe7441 |
| Metric | worst-case Prague exec_gas, minimize |
| Original reference | 62,699 gas |
| Latest observed merged PR #292 | 3,811 gas, 1,947 bytes |
| Minimum improvement | 630 gas |
| Indicative ceiling | 3,181 gas (not a live ledger observation) |
| Hard bound | 1,500 gas |
| Maximum runtime | 2,048 bytes |
| Artifact | evm-equivalence-v1 |
| Compiler | solc 0.8.37+commit.f401782d; Prague; exact runtime rebuild |
| Reference compilation | optimizer enabled, 200 runs, no metadata/no CBOR |

Reference field F = F_p[X]/(X^5+X^2-1), p = 2^31-2^24+1 = 2130706433. Five canonical coefficients in low 160 bits, 32-bit stride; upper 96 bits zero. All nine field words (8 evaluations and claim) must be canonical or revert. Preserve ABI, calldata lengths, selector, value behavior, trailing bytes and return/revert bytes exactly. Sumcheck flag is equality of field sum to claim, returned even when false; must not turn a false flag into a revert.

Transcript: initial Keccak-256 of transcript || root (64 bytes); for r=0,1,2 hash previous state || r encoded as a 32-byte word. Extract five 48-bit chunks at offsets 48*k, reduce mod p. For each round fold adjacent pair L,R into L+alpha_r*(R-L), 8→4→2→1. Reduce polynomial by X^5=1-X^2. Absorb final packed canonical folded word into state with exact 64-byte hash input. Return 96 bytes (nextState, folded, bool). Never change transcript, challenge derivation, modulus, domain, comparison, failure behavior or externally observable semantics. No substitutes for Keccak, no precomputed output based on test cases, no relaxed constraints.

## 4. Existing work and mathematical hypotheses

Resume research/ethpq/whir_johnson_packed_product.mjs (commit 3fdeed630ea37bcb376bd44dc52d29b28f07a4bc), CI run 48943496461 job 150533765985: 16,433 multiplication + 1,024 complete arithmetic fold checks; two negative controls. This is an arithmetic model only, supplied challenges rather than actual transcript/ABI; no EVM gas or official proof. It splits degree-4 inputs into 3+2 limbs at radix 2^64; four packed multiplications plus one scalar recovery of truncated degree four. Bound 3(p−1)^2 = 13619729698098511872 < 2^64. Do not confuse fewer MULs with lower gas; extraction and repacking can dominate, and stock solver may dislike wide variable products.

Evaluate, rank and falsify hypotheses:
1. Reproduce PR #292 exact source, hash, gas, runtime and proof as control. Map opcode, stack and memory costs; identify critical path vs current candidate. Credit upstream and avoid duplicates. The accepted design uses two outer branches packed at 128-bit stride and overlapping memory loads, signed interpolation matrices, field-zero bias and sum reuse. Do not relabel it as novel.
2. Prototype 3+2 radix64 product; derive every coefficient and reduction equation explicitly. Compare full packing/extraction costs with schoolbook, signed linear transforms and accepted control. Use modular word semantics, not arbitrary precision assumptions.
3. Investigate lower-complexity bilinear decompositions (Karatsuba, Toom-Cook/interpolation, sparse polynomial products), only when all denominators are invertible and reductions prove exact. Evaluate interpolation overhead and term order proof cost.
4. Derive joint folding across independent pairs with provable lane bounds, signed differences, lazy reduction schedules, exact bias multiples of p, reduction matrix fusion and reusable challenges. Investigate last-round specialization, not skipping any arithmetic.
5. Optimize KoalaBear modular reduction only with proved quotient/remainder bounds; compare native MOD/ADDMOD versus safe pseudo-Mersenne/Barrett/Montgomery forms. Avoid multiplication and carry complexity that cannot pass official solver.
6. Explore EVM codegen: live intervals, DUP/SWAP depth, constant reuse, MLOAD windows, safe memory layout, hash window reuse, fewer pushes, accumulator scheduling, packed output and canonicity/sumcheck reuse. Every modification must preserve exact observables, code cap, opcode policy and deterministic rebuild.
7. Bounded superoptimization over equivalent, well-typed arithmetic expressions or instruction schedules using enumerative search, dynamic programming or Z3. Prove identities rather than infer from examples. Limit search to pure arithmetic/locally authorized code; no arbitrary command generation or external system probing.
8. Prefer changes preserving the reference proof expression structure when gas is close to threshold. Benchmark independent hypotheses separately, then combine only proven compatible ones. Discard dominated candidates and preserve a failure ledger. Never make unproved cross-lane assumptions.

## 5. Required engineering toolchain

Use existing free local/Codespaces/GitHub Actions resources. No paid resources; if unavailable, record missing tool and use approved free alternative. Pin versions/hashes and document installation/reproduction:
- bash, git, gh CLI (authenticated existing account, account age >=30 days), curl, jq, SHA-256, Python >=3.12, Node >=22.22, exact BigInt arithmetic; standard unittest/pytest and deterministic seeds.
- Python/SymPy for algebraic expansion, polynomial identities, exact rational/integer bounds; optional SageMath or PARI/GP for independently checking finite-field calculations if already available. No dependence on them in official artifact.
- Z3 pinned to official Dockerfile; optional SAT/SMT diagnostics (cvc5, python-sat/CaDiCaL) only when useful and available. Proof queries must check counterexamples under exact constraints; UNSAT is required; UNKNOWN/timeouts are not success. Do not claim an optional tool was installed or run without evidence.
- solc 0.8.37+commit.f401782d, Yul/Solidity, optional deterministic raw-EVM assembler with source attribution, Foundry Anvil v1.7.1, official EVM execution/gas tools and revm when supported; compiler options recorded byte-for-byte.
- Official pnp client at current reviewed pin; exact `ratchet` Python modules; pinned checker container from official Dockerfile. Previously used image ghcr.io/muncleuscles/open-math-ratchet-v1@sha256:71dc4879cd4f5615ee540b8b24b3653e59b26a71decb982d15d7528c8ccdaf10; independently verify it matches current protocol. Do not assume older toolchain remains valid.
- GitHub Actions with read-only contents, immutable checkout actions, isolated offline candidate execution (no credentials, network none, read-only filesystem, non-root, capability drop, bounded memory/CPU/time, private scratch directory). Separate network fetch stage from pure checker. Never run arbitrary model-generated commands with secrets. No production changes or deployment needed.
- OpenRouter optional research assistant only: existing secret OPENROUTER_FREE_KEY, follow AUTONOMOUS-RESEARCH-V2 zero-cost allowlist and bounded quota; do not expose secret, use paid routing, transmit private code or rely on model claims as proof. Local deterministic math and toolchain remain authoritative.

## 6. Acceptance ladder and actual verification

A. Baseline control: exact accepted artifact rebuild and stock checker reproduce; capture time, peak RSS, gas, runtime, compiler and bytecode hash. Verify that the live frontier still has a nonempty window.
B. Algebra: compare independent schoolbook, polynomial reduction and candidate at basis vectors, all-zero, max canonical, dense mixed values and fixed seeds. Prove carry, borrow, overflow, signed bias and word truncation; check every coefficient and challenge extraction. Include deliberately broken candidates as negative controls.
C. Full reference differential tests: real Keccak-256 (not SHA3-256), all three challenges, transcript and output packing; valid and invalid cases, top bits, each limb at p−1,p,p+1, all-ones, zero, claim equality/inequality, short calldata, wrong selector, callvalue, extra trailing bytes, invalid claim, adversarial boundaries and reproducible random inputs. Verify all return bytes or exact revert behavior against compiled official reference, not source model alone. Run official full corpus first. Test every supported branch. Record test count and failures.
D. Compile each candidate, enforce 2,048 byte cap, verify runtime hash, static policy, opcode restrictions and exact rebuild. Measure worst-case actual execution gas using unchanged official measurement; compare against accepted control and latest-final cutoff. Preserve opcode counts and proof complexity. A heuristic cost estimate is never a measurement. If no candidate meets cutoff, report honest failure and continue a distinct bounded hypothesis.
E. Full-domain equivalence via unchanged official verifier. Respect official path, solver, gas, timeout and memory rules. If resource failure, save exact stage, peak memory, stderr, solver stats and counterexample when present; do not blindly retry. Independent compositional certificates may help diagnose but cannot substitute for official compiled-reference equivalence or hosted preflight. If official checker needs changes, seek general sound maintainer-approved integration through normal upstream review; no target-specific exceptions, no bypasses.
F. Only after a valid candidate passes local diagnostics and full proof, refresh finalized frontier and current rules. Check novelty, licensing, related contributions and one-active-initial-claim rule. Stop if stale, duplicate, superseded or window empty. Local results are diagnostics, not production evidence.
G. Follow current AGENTS.md process: use existing verified wallet/account, scaffold with official pnp ratchet-init (do not guess wallet), exactly two new files in one commit on authorized contribution fork, artifact and submission record, valid SPDX/attribution, no placeholders, source <=65,536 chars, submission <=16,000 UTF-8 bytes, artifact limit 48 MiB. Preserve third-party license/credits; comply with current contribution license. Static/local check; non-draft upstream PR against research; hosted pnp preflight with exact PR bytes. Do not post multiple speculative submissions or claim credits for variants. Do not bypass signing or consent. After official hosted PASS and fresh frontier, use only existing owner-authorized reviewed signing flow, same verified GitHub author/Studionet wallet and current intake/policy. If signing requires approval or credentials are unavailable, stop at ready-to-sign, state exact blocker. Testnet only, zero real funds, no new wallet, no key exposure. Follow official sign/post/submit/status instructions and permitted retry rules. Never claim or execute real-fund operations. Keep submission/transaction IDs, finalized acceptance and verified Portal GLP evidence. Do not assume a fixed GLP amount per contribution.
H. Official success means finalized accepted record and verified credited Portal status. If only proof-ready, count zero new credited. Count distinct accepted improvements in Mission 10; no artificial splitting, duplicate accounts, note farming or exploit of race conditions.

## 7. Autonomous execution within existing infrastructure

Use a bounded resumable research loop, not an indefinite chat promise. Persist one typed record per hypothesis with id, parent, novelty/prior art, math assumptions, source hash, bytecode hash, compiler/checker pin, latest-final frontier, seed, tests, gas, code size, proof result, timing, memory, failure class, next action and evidence URLs. State transitions: discovered → model_checked → compiled → screened → proof_ready → hosted_preflight_passed → authorized_submission → finalized_accepted → portal_credit_verified. Also track blocked, rejected, superseded, timeout, unknown, infra_failed. No advancement without evidence.

Use repo's existing scheduling and free resource limits; read and reconcile actual workflow runs, job logs and external IDs, persist checkpoints; avoid duplicate jobs via leases and idempotency. One bounded experiment at a time, no infinite loop; record next action for the next scheduled invocation. Use a workflow dispatch or one-shot branch CI only if supported and reviewed. Do not create overlapping cron workflows, override existing emergency stop, bypass budgets, increase quotas without owner consent, or claim unattended runtime when none exists. Respect Start/Stop/Emergency Halt. Preserve unrelated files and branch history. Do not merge to main without reviewed tests and owner authorization. Check Falcon issue #280 and GF128 issue #284 at existing monitoring cadence; reply only to substantive maintainer changes and keep them separate. Existing #260 credited remains intact. If WHIR is infeasible after bounded experiments, document why and select another active distinct defensive target based on live feasibility rather than repeat failed hypotheses.

## 8. Deliverables and immediate order of work

1. Read existing branch and latest source rules, verify current frontier with a public read-only adapter and retrieve exact accepted control.
2. Reproduce the current 3,811-gas control; reproduce existing arithmetic model; create full ABI/transcript differential harness.
3. Create actual Yul/assembler candidates in research/ethpq, gas-cost breakdown, pinned compiler build and isolated screen workflow. Screen several distinct hypotheses and keep best immutable artifacts. Prioritize proof tractability.
4. Run actual tests now; collect actual CI job ID and results. Do not claim tests not yet run or give ETA promises. Continue from state when next invoked.
5. Preserve a reproducible research notebook (math derivations, test seeds, negative controls, candidate hashes, opcode accounting, proof evidence and failed hypotheses), machine-readable evidence JSON and concise dashboard-compatible status. Store secrets nowhere in code or logs.
6. On qualification, follow ladder F–H with official rules, actual review and verified acceptance. If blocked, report exact next action and evidence, not an invented victory.

Return a concise status in owner-friendly Hindi/Hinglish with: current target, latest-final frontier/time, candidate gas/bytes, test counts, proof status, live run URL, commit link, blockers, next experiment, and official accepted/credited count out of 10. Distinguish measured from estimated, local from hosted, and credited from pending. The owner is Android-only; provide links and minimal manual steps only when genuinely required.

**Start execution on the existing WHIR branch now. Do not just rewrite this prompt. No guaranteed win: earn acceptance through reproducible evidence and official rules.**
