# LeanPCS Sumcheck V2 — reproducible proof limitation (research only)

## Exact candidate

- Target: leanpcs-privacy-piop-sumcheck-evm
- Candidate SHA-256: `02968e46083daa70037d6d22a4ac02d7446f2e6df41db2f72028cff46fa2f8dc`
- Runtime: 869 bytes.
- Pinned public corpus maximum: 19,429 gas (not a certified universal worst-case metric).
- Finalized frontier observed at 2026-12-13T06:43:58Z: 25,710; cutoff 22,960.
- Reference descriptor: `6fc040e9e322c592f4e71d55a16f92686e53928457d206bc8d471e603a4d87cd`.
- Checker: `2721681181c33ead8a4f251b5c167d7055a16a0c`.
- Reproduction: [exact candidate workflow](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49078101358).

## Observed evidence

The exact rebuild, 21 public corpus cases, 16,384 basis-product checks,
4,096 randomized two-product rounds and 512 sparse correction checks passed.
The stock checker reported Z3 unknown on a return/return path pair and
the workflow timed out. No counterexample was reported; neither that fact
nor the tests establish whole-program equivalence or official qualification.

## Independent experiment

[Compositional certificate source](./compositional_certificate.py) and
[isolated workflow](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49083092960)
attempt to certify candidate/reference field subroutines as exact Boolean
polynomials, prove canonical domains at symbolic call sites, and compare
all observable path pairs using a common commutative field abstraction.

The experiment is not the stock verifier and cannot authorize submission.
No results are claimed before its logs are checked. A failed or unknown
obligation remains unresolved. Gas qualification requires the official
metric and fresh finalized state.

## Maintainer review request (draft; not sent)

Would maintainers consider an independently reviewable exact-bytecode
polynomial certificate and call-domain composition as research evidence
for addressing the return/return solver limitation? If the experiment
passes, we can supply immutable source, candidate hash, complete obligation
logs, and negative controls. Please advise whether an approved proof
method exists; we will not substitute a local verdict for official acceptance.

## Verified update: independent composition

[Run 49083092960](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49083092960)
certified both exact field multiplication routines against 50,997
Boolean monomials with zero residual, rejected the candidate mutation,
and discharged all 24 symbolic call-domain obligations. Fourteen of
15 outcome-pair mismatch predicates were UNSAT; the remaining
return/return pair exceeded the resource limit. Full equivalence remains
unproved.

## Staged follow-up

[Staged composition source](./staged_composition.py) and
[run 49084295863](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49084295863)
split the joint success-path obligation into chronological hash-preimage
and field-input equalities, guard path pairs and both ABI return words.
Common symbolic results are justified only by sequentially discharged
input obligations. A modified return-word negative control is included.
The experiment is running; no additional result or acceptance is claimed.
Maintainer request remains a draft pending evidence review.
