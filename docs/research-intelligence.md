# ETHPQ verification and competitive evidence

The board reconciles the official December 9, 2026 activity index with finalized archive records across all five ETHPQ tracks. It requires matching ledger, policy, record ID and GitHub author, and a valid wallet binding. The denominator is matched credited plus rejected Season 1 records. Pending cases and Season 0 calibration are excluded. The official archive and activity index had 59 finalized records without a usable join, so this board covers matched records. Native research points and Portal GLP are independent ledgers. [Activity index](https://pnp.fun/ethereum-pq/activity.json) · [Contribution archive](https://pnp.fun/contribution-archive.json) · [Official progress](https://pnp.fun/ethereum-pq/progress.json)

| Contributor | Credited / decided | Native author points |
| --- | ---: | ---: |
| @MuncleUscles | 73 / 84 | 34829 |
| @acastellana | 61 / 67 | 31470 |
| @using-system | 53 / 57 | 54155 |
| @JspIIV | 53 / 67 | 20223 |
| @PowerVANO | 50 / 56 | 22895 |
| @banse | 42 / 43 | 18925 |
| @zuoji-dev | 28 / 47 | 15825 |
| @halihalibt | 26 / 39 | 8800 |
| @hrishikeshio | 25 / 26 | 12821 |
| @Hex-Capital | 19 / 19 | 8882 |

Agent 698 has one credited decision in the matched archive with 300 native author points. The existing 300 GLP Portal payment has separate authenticated evidence. [Accepted PR](https://github.com/MuncleUscles/verified-ethereum/pull/260) · [Portal verification](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48147844544)

## Checker-compatible engineering

The table records the 09:32 IST snapshot. A second official join at 15:06 IST raised @banse's total from 42 of 43 to 44 of 45 decisions and from 18,925 to 19,550 native author points. Of those 44 credits, 34 were Lean-checked statements across three tracks and 10 were checker-verified ratchets. The accepted ratchet artifact bytes matched all ten archive digests. Eight used optimizer-disabled Yul with the general EVM checker, one used optimized Solidity with that checker, and one used Python assembly with the staged Keccak checker. These counts support selecting a target with a checker appropriate to the computation before optimizing implementation gas. [Official activity](https://pnp.fun/ethereum-pq/activity.json) · [Archive](https://pnp.fun/contribution-archive.json) · [Optimized Solidity](https://github.com/MuncleUscles/pq-ratchets/pull/109) · [Staged Keccak](https://github.com/MuncleUscles/pq-ratchets/pull/139) · [Stack-resident WHIR](https://github.com/MuncleUscles/pq-ratchets/pull/169)

In PR 116, @banse attributed the work to an owner-operated Codex session on a Mac. The submitted Yul uses three compact partial products for the final scalar fold and uses `SIGNEXTEND` masks for the paired kernel. The reproducible artifact pins Solidity 0.8.37, Prague, and an optimizer-disabled source build. The submission record identifies the source base, exact target and provenance. Hosted preflight and acceptance are independently visible. Private prompts, configuration and account GLP are unavailable. [PR 116](https://github.com/MuncleUscles/pq-ratchets/pull/116) · [Hosted verification](https://github.com/MuncleUscles/pq-ratchets/runs/147655169307)

Accepted PR 173 brings the live coset frontier to 13,447 gas. A local pinned rebuild matched the artifact, and the official corpus reproduced 13,447 gas on Anvil. PR 152 brings leanPCS sumcheck to 25,710 gas. Latest-final ledger reads gave next thresholds of 11,847 for the coset target, 22,960 for sumcheck, and 5,772 for WOTS+C. [Coset PR 173](https://github.com/MuncleUscles/pq-ratchets/pull/173) · [Sumcheck PR 152](https://github.com/MuncleUscles/pq-ratchets/pull/152) · [WOTS+C PR 113](https://github.com/MuncleUscles/pq-ratchets/pull/113)

The candidate at 9,501 gas uses a different residue convolution and contains variable-by-variable `MUL` terms. The official bit-level fallback deliberately declines that expression shape. Earlier whole-program runs reached the exact bit-vector-to-integer fallback, crashed or timed out, and produced no proof. The isolated symbolic gas witness, deterministic kernel certificate and differential tests support the hypothesis. They leave complete EVM equivalence pending. The latest official protocol revision adds target-specific partitioning for Falcon, while the reviewed coset target still uses the general checker. [Current verifier](https://github.com/MuncleUscles/pnp.fun/tree/b27b6f5b323fed09eb0d36649801bf469c33fced/ratchet)

The scanner now ranks the 11 current gated ratchet targets using local proof readiness and the unresolved prior result. The coset hypothesis moved behind the nine known-toolchain targets and the staged Keccak target. For a fresh design, favor bounded bitwise expressions and current frontier checks, run quick concrete tests, then reserve compute for independent complete verification. Acceptance rates in the table describe observed past decisions. They do not forecast Portal credit.

## Paired radix-16 candidate evidence

The local candidate targets `leanpcs-gf128-mulfield-coset8-evm`. Its 1,829-byte runtime has SHA-256 `bcae52114ea6e85ebaf9e406624f98738bb5b8c5b8a9895a5c99a11ab0be2c9b`. Solidity `0.8.37+commit.f401782d` rebuilt the artifact with the optimizer disabled and Prague EVM semantics. Measurement used the pinned interpreter and Foundry 1.7.1 Anvil. Five symbolic reference paths yielded 161,193 gas; three candidate paths yielded 9,501 gas. Both worst cases replayed on Anvil. The 10 valid and 12 behavior vectors and additional 326 differential cases matched. The 8,192-term algebraic certificate covers the carry-less kernel under its operand invariants. Full functional equivalence and hosted preflight remain open. [Pinned checker](https://github.com/MuncleUscles/pnp.fun/tree/b27b6f5b323fed09eb0d36649801bf469c33fced/ratchet)

## Measured verification follow-up

The [source certificate](../research/ethpq/coset_certificate.py) binds the exact source and runtime digests of the local candidate and the accepted PR 116 artifact. Their Yul callers share the same digest outside the paired kernel. The shared callers mask the first operand to 64 bits and place the second operand in word regions 64–127 and 192–255. The certificate derives the same 8,192 Boolean monomials from the previous `SIGNEXTEND` kernel and the replacement. It checks the 256-bit product boundary, radix-16 coefficients bounded by 15, disjoint digits and selection of parity bits. The compiler settings and artifact bytes were checked separately in the pinned local toolchain. The source certificate reports `official_evm_equivalence: false`. Submission still requires the official whole-program verdict. [Accepted artifact](https://github.com/MuncleUscles/pq-ratchets/blob/5356e45316584321031c8200816c1b1807dfbd34/research/artifacts/r-gf128-202612081527.json)

Run the certificate with the original JSON files. It rejects a change to either artifact, compiler metadata or shared caller context.

```sh
python -B -O research/ethpq/coset_certificate.py pr116.json candidate-with-provenance.json
```

The independent control runs used the unmodified pinned official checker. PR 173 passed at 13,447 gas in 54.77 seconds and 200,552 KiB peak RSS. PR 104 passed at 4,294 gas in 22.50 seconds and 140,428 KiB peak RSS. The code for the 9,501-gas candidate reached the exact mixed bit-vector and integer fallback and exceeded its earlier 720-second limit. The observed memory trace plateaued around 334 MiB in an 8 GiB cgroup, so the evidence favors solver complexity. The public checker currently supplies no supported coset-specific partition. [Coset control](https://github.com/MuncleUscles/pq-ratchets/pull/173) · [Bit-unpack control](https://github.com/MuncleUscles/pq-ratchets/pull/104) · [Pinned checker](https://github.com/MuncleUscles/pnp.fun/tree/b27b6f5b323fed09eb0d36649801bf469c33fced/ratchet)

The live wallet intake moved to client `ef268c9761e51bc69fbcb5df12be6fc15b4929bf`. Its changes relative to the measured revision leave the `ratchet/` source tree unchanged. Hosted verification and intake eligibility still follow the current upstream pin. [Official intake](https://github.com/MuncleUscles/pq-ratchets/blob/fe3dc1c46f3c303324bd593cf6eb173ea30008c1/.open-math/wallet-intake.json) · [Verifier comparison](https://github.com/MuncleUscles/pnp.fun/compare/b27b6f5b323fed09eb0d36649801bf469c33fced...ef268c9761e51bc69fbcb5df12be6fc15b4929bf)

A separate run against that exact current client revision stopped at the 900-second local budget after 900.25 seconds. The checker process peaked at 346,876 KiB sampled RSS under the 8 GiB cgroup. The cgroup reported zero OOM events. The checker emitted no verdict, so the source-level result leaves the official EVM equivalence gate open.

A later `latest-final` read enumerated all 21 official ratchets. The coset, sumcheck and Dilithium bit-unpack cutoffs remained 11,847, 22,960 and 2,844. SHAKE moved to 4,670 accepted gas and a 3,950 cutoff. WOTS+C moved to 5,716 accepted gas and a 4,956 cutoff. Agent 698's open sumcheck and WOTS+C proposals remain superseded by the finalized criteria. [Native ledger](https://explorer-studio.genlayer.com/address/0xb8b9102Db3777C43113046E4470e33e5fa358A53) · [SHAKE PR 186](https://github.com/MuncleUscles/pq-ratchets/pull/186) · [WOTS+C PR 183](https://github.com/MuncleUscles/pq-ratchets/pull/183) · [Earlier sumcheck](https://github.com/MuncleUscles/pq-ratchets/pull/107) · [Earlier WOTS+C](https://github.com/MuncleUscles/pq-ratchets/pull/108)

| Original experiment | Pinned corpus gas | Runtime bytes | Decision |
| --- | ---: | ---: | --- |
| Bitwise coset, 4 bits per iteration | 41,946 | 1,527 | Above the 11,847-gas cutoff |
| Bitwise coset, 8 bits per iteration | 37,626 | 1,607 | Above cutoff |
| Bitwise coset, 16 bits per iteration | 35,466 | 1,767 | Above cutoff |
| Bitwise coset, 32 bits per iteration | 34,386 | 2,087 | Above cutoff and 2,048-byte cap |
| Bitwise coset, fully unrolled | 26,124 | 2,444 | Above cutoff and byte cap |
| Dilithium bit-unpack with 24 disjoint shift masks | 21,961 | 338 | Above the 2,844-gas cutoff |
| WHIR PCS folding with packed schoolbook coefficients, optimized and unrolled | 7,724 | 2,145 | Above the 3,955-gas cutoff |

All five coset alternatives matched the 10 valid and 12 behavior vectors. The independent bit-unpack experiment matched 8 valid and 6 behavior vectors. Three WHIR variants matched 4 valid and 9 behavior vectors. The WHIR experiment fit four cross terms in each 64-bit digit and recovered the truncated top product separately. The optimized loop and nonoptimized unrolled variants used 9,757 and 12,243 gas. The accepted 5,235-gas stack implementation remains ahead. These experiments stopped after concrete screening. Next-stage research should preserve a proof-friendly representation, share selections and intermediate reductions, and reserve formal runs for a current frontier candidate. [Coset target rules](https://github.com/MuncleUscles/pnp.fun/blob/b27b6f5b323fed09eb0d36649801bf469c33fced/ratchet/targets/leanpcs-gf128-mulfield-coset8-evm/target.json) · [Dilithium target rules](https://github.com/MuncleUscles/pnp.fun/blob/b27b6f5b323fed09eb0d36649801bf469c33fced/ratchet/targets/ethdilithium-bitunpack-evm/target.json) · [Accepted WHIR PR 7](https://github.com/MuncleUscles/pq-ratchets/pull/7)
