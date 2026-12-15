# Falcon shared boundary corpus — independent cross-review

Source: [eser07's tests-only patch](https://github.com/MuncleUscles/pnp.fun/issues/280#issuecomment-7679280565), posted 2026-12-13 19:55:43 UTC. Earlier [independent report](https://github.com/MuncleUscles/pnp.fun/issues/280#issuecomment-7679094867) reports all four implementations matching 14 scalar cases in two execution environments, including our rebuilt 34,658-gas diagonals candidate. Those are the author's reported results; do not conflate them with this cross-review.

## Independently checked arithmetic

The 64 added lines of the supplied diff were inspected. It creates only a reference regression test file. No proof tactic changes. A separate scalar calculation of the submitted vectors and centered modular differences produced all 10 expected outcomes:

| Case | Norm | Expected and independently computed result |
|---|---:|---|
| s2 below threshold | 34,034,725 | true |
| hashed below threshold | 34,034,725 | true |
| s2 at threshold | 34,034,726 | true |
| hashed at threshold | 34,034,726 | true |
| s2 above threshold | 34,034,727 | false |
| hashed above threshold | 34,034,727 | false |
| s2 = q-1 | 1 | true |
| s2 = q | invalid | false |
| s1 = q | invalid | revert |
| hashed = q | invalid | revert |

Parameters: n=512, q=12,289, inclusive bound 34,034,726. Centering maps canonical residue r>6,144 to r-q. Independent check uses squared centered s2 and hashed-minus-s1 terms, after canonical checks. This is finite scalar regression validation, not execution of the bytecode.

## Reproducible bytecode replay

The [attributed patch](falcon-boundary-corpus/tests-only.patch) is preserved verbatim from the discussion. [Concrete replay](falcon-boundary-corpus/replay.py) runs both original test methods against the pinned reference and again against the independently compiled candidate; 10 concrete cases per implementation. The [isolated CI workflow](../../../.github/workflows/falcon-shared-boundary.yml) uses the public protocol pin 4990e5ece1aba32062c71b1264b27c75ac70ccbf and pinned published checker container with no network access at runtime. It applies the patch only to a disposable checkout and checks that it adds only the test file. It checks exact reference and candidate runtime hashes before testing. No solver tactic modified, no hosted preflight request or submission. CI results must be read from the actual job before claiming bytecode PASS.

Reference SHA-256: ee5bf43e8be8b0cb35d748a9b9d5fe4d48fdf477afb30b81e9d52209a3d945ef.
Candidate SHA-256: b7a4c50d224a30eeef5d3a55336e3acb2f65efca65f0594fcdacaa96bb3090d0 (893 bytes, historical measured gas 34,658).

Official [PR #495](https://github.com/MuncleUscles/pq-ratchets/pull/495) remains open at the original submission. The concrete checks do not prove equivalence across all inputs or establish official eligibility/credit. Do not change the upstream submission or verifier enrollment based on these tests.
