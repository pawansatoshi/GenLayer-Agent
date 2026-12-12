# GF128 coset8: reproducible independent proof and normalization proposal

**Status:** research evidence only. The official `evm-equivalence-v1` verdict has not passed; no ratchet submission or reward claim is made.

## Reproduction and immutable evidence

- Target: `leanpcs-gf128-mulfield-coset8-evm`.
- Candidate: Sparse Karatsuba plus scalar reuse, compiled using pinned solc 0.8.37+commit.f401782d with Yul optimizer disabled.
- Runtime SHA-256: `8c50b8d36f30bd7d0ad1abff5917545d3e5e689e983a61aed01e216d308c757a`; 959 bytes.
- Official checker revision: `d650601451e51ac9cd04687b176544531d5d32d5`.
- Pinned image digest: `sha256:71dc4879cd4f5615ee540b8b24b3653e59b26a71decb982d15d7528c8ccdaf10`.
- Scaffold: pq-ratchets commit `5356e45316584321031c8200816c1b1807dfbd34`, `research/artifacts/r-gf128-202612081527.json`; SHA-256 `743ffbfb0589e4182625d4a95d8ec6323f52285b2fd8d414fd0d2a53244dc1a2`. Preserve the scaffold's upstream attribution and MIT SPDX header.
- [Gas screen and official timeout](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48841415035/job/150182105102): 9,687 gas, reference 161,193; observed cutoff 10,140 on Dec 11, 2026, not a guarantee of current frontier. Official proof timed out at 900.124 s.
- [Exact kernel proof](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48849147015/job/150209555940): 196 instructions, 8,192 terms, zero residual terms, 512 residual terms with omitted correction, 120/120 concrete calls.
- [Compositional proof](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48850141003/job/150213052960): all 12 symbolic call domains and all 15 reference/candidate path pairs UNSAT, including identical observable outcomes; STATICCALL semantics, not a gas theorem. Independent custom symbolic summary, not an official verdict.
- [Immutable workflow and all scripts](https://github.com/pawansatoshi/GenLayer-Agent/tree/613e38242d2647e0bf2b3d43efa20e44259245a4): reproduce the kernel and whole-program research proof using the pinned toolchain. The workflow rebuilds byte-for-byte and fails closed on mismatched hash. Artifact [16556584338](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48850141003/artifacts/16556584338) expires 2027-01-10.
- [Small-instance regression](https://github.com/pawansatoshi/GenLayer-Agent/commit/59b6842de6147ca3e2872221ed76a2ba800d0224): `node research/ethpq/coset_radix_parity_regression.mjs`. 3,136 exhaustive input pairs; saturation negative control detects a difference.

## Proposed general lemma (not an implemented official normalizer)

Let A and B be words with possible set bits only at positions spaced by radix stride s, on a common residue lattice. Their ordinary integer product has digit coefficients c_k equal to sums of Boolean products. If every coefficient is strictly less than 2^s (bound on number of contributing pairs suffices), then no interdigit carry occurs. Masking the lowest bit of each radix digit yields the carryless convolution on that lattice. XOR-linear input expressions remain individual Boolean bits, so the bound depends on positions, not the count of expanded GF(2) monomials. Require all retained positions in the word width; a first implementation can conservatively reject any product whose support extends beyond that width. A separate disjoint-product lemma applies when each output bit has at most one contributing pair.

Possible checker design: recognize only structurally established sparse supports; derive a conservative coefficient bound; replace only a matching parity projection with the mathematically equal Boolean convolution. Do not rewrite unsupported terms, unrestricted MUL, or projections of higher digit bits. Do not infer constraints from samples. Validate exact word semantics for any accepted rewrite, preserve every observable behavior and the original gas measurement, and keep the stock solver path on unrecognized expressions. This document proposes a review direction; it is not a patch to the official checker.

## Review criteria

1. Independently review the lemma and its support analysis, including modular word semantics.
2. Regression coverage for saturation (bound violated), misalignment, non-parity masks, overlapping products, and width boundaries; retain ordinary solver fallback. Current regression is only a small-instance positive test and one saturation negative control, not full checker regression coverage.
3. Review whether a general guarded rewrite or independently checked compositional certificate is an officially supported approach. See pnp.fun PR #224 as precedent for a different exact normalization, not approval of this proposal.
4. Re-run the unchanged official acceptance process after maintainers approve any relevant checker change and publish its pin. Confirm the live frontier before submission. No relaxed equivalence, special-case acceptance, or points exception requested.
