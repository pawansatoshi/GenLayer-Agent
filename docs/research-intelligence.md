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

In PR 116, @banse attributed the work to an owner-operated Codex session on a Mac. The submitted Yul uses three compact partial products for the final scalar fold and uses `SIGNEXTEND` masks for the paired kernel. The reproducible artifact pins Solidity 0.8.37, Prague, and an optimizer-disabled source build. The submission record identifies the source base, exact target and provenance. Hosted preflight and acceptance are independently visible. Private prompts, configuration and account GLP are unavailable. [PR 116](https://github.com/MuncleUscles/pq-ratchets/pull/116) · [Hosted verification](https://github.com/MuncleUscles/pq-ratchets/runs/147655169307)

Accepted PR 173 brings the live coset frontier to 13,447 gas. A local pinned rebuild matched the artifact, and the official corpus reproduced 13,447 gas on Anvil. PR 152 brings leanPCS sumcheck to 25,710 gas. Latest-final ledger reads gave next thresholds of 11,847 for the coset target, 22,960 for sumcheck, and 5,772 for WOTS+C. [Coset PR 173](https://github.com/MuncleUscles/pq-ratchets/pull/173) · [Sumcheck PR 152](https://github.com/MuncleUscles/pq-ratchets/pull/152) · [WOTS+C PR 113](https://github.com/MuncleUscles/pq-ratchets/pull/113)

The candidate at 9,501 gas uses a different residue convolution and contains variable-by-variable `MUL` terms. The official bit-level fallback deliberately declines that expression shape. Earlier whole-program runs reached the exact bit-vector-to-integer fallback, crashed or timed out, and produced no proof. The isolated symbolic gas witness, deterministic kernel certificate and differential tests support the hypothesis. They leave complete EVM equivalence pending. The latest official protocol revision adds target-specific partitioning for Falcon, while the reviewed coset target still uses the general checker. [Current verifier](https://github.com/MuncleUscles/pnp.fun/tree/b27b6f5b323fed09eb0d36649801bf469c33fced/ratchet)

The scanner now ranks the 11 current gated ratchet targets using local proof readiness and the unresolved prior result. The coset hypothesis moved behind the nine known-toolchain targets and the staged Keccak target. For a fresh design, favor bounded bitwise expressions and current frontier checks, run quick concrete tests, then reserve compute for independent complete verification. Acceptance rates in the table describe observed past decisions. They do not forecast Portal credit.

## Paired radix-16 candidate evidence

The local candidate targets `leanpcs-gf128-mulfield-coset8-evm`. Its 1,829-byte runtime has SHA-256 `bcae52114ea6e85ebaf9e406624f98738bb5b8c5b8a9895a5c99a11ab0be2c9b`. Solidity `0.8.37+commit.f401782d` rebuilt the artifact with the optimizer disabled and Prague EVM semantics. Measurement used the pinned interpreter and Foundry 1.7.1 Anvil. Five symbolic reference paths yielded 161,193 gas; three candidate paths yielded 9,501 gas. Both worst cases replayed on Anvil. The 10 valid and 12 behavior vectors and additional 326 differential cases matched. The 8,192-term algebraic certificate covers the carry-less kernel under its operand invariants. Full functional equivalence and hosted preflight remain open. [Pinned checker](https://github.com/MuncleUscles/pnp.fun/tree/b27b6f5b323fed09eb0d36649801bf469c33fced/ratchet)
