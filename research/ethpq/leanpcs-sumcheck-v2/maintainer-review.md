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

## Verified final staged result (13 December 2026)

The independent staged run completed successfully, with both exact field
certificates matching 50,997 monomials and zero residuals, 24/24 canonical
call-domain checks, 14/14 guard-pair checks, 33/33 hash-preimage word
checks (eight hashes), 12/12 field-operation input checks, and 2/2
return-word mismatch checks UNSAT. The deliberate return mutation was
SAT and the kernel mutation was rejected. The final independent verdict
is `proved`, scoped to observable return behavior under the stated
compositional proof model. It is **not an official checker verdict**.
The official checker has not accepted the candidate, and 19,429 remains
a corpus maximum rather than an officially established worst-case gas
metric.

- [Pinned implementation and workflow](https://github.com/pawansatoshi/GenLayer-Agent/tree/6c9a17df81710f73af711a1da8070dd9bca1e047/research/ethpq/leanpcs-sumcheck-v2)
- [Successful staged run](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49084295863/job/150986078119)
- [Preserved JSON evidence](https://github.com/pawansatoshi/GenLayer-Agent/blob/75f12fdcfa07342aec3d923804b1a20b259e497a/research/ethpq/leanpcs-sumcheck-v2/staged-proof-evidence-49084295863.json)
- [Workflow artifact](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49084295863/artifacts/16663149326) (expires 2027-03-13; SHA-256 archive digest recorded in JSON).

Request: review whether the proof decomposition can inform a sound,
officially supported equivalence implementation. We seek technical
guidance, not an exception, automatic acceptance, or reward based on
the independent result. No signed claim, preflight or Studio transaction
has been made for this candidate.
