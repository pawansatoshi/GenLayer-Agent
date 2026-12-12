# Review proposal: compositional verification of guarded packed arithmetic

Status: research prototype; no official checker modification, acceptance or claim.
Context: [PNP issue #280](https://github.com/MuncleUscles/pnp.fun/issues/280), [Falcon PR #495](https://github.com/MuncleUscles/pq-ratchets/pull/495).

## Reproducible observations

- [Generic sparse-square projection tests](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49001259924/job/150718309275): 10 tests passed, 42,240 exhaustive concrete checks; 640 structurally eligible nodes in the candidate symbolic output.
- [Monolithic solver experiment](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49003047057/job/150724097974): one path pair remained unknown and a subsequent pair terminated with exit 137 after 640 substitutions. The normalization alone did not solve the entire miter.
- [Combined independent verification](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49003739543/job/150726295133): exact compiled-reference linkage (5 length/selector domains, 7 paths, 87,033 steps), candidate linkage (3 paths, 15,056 steps), scalar SMT and integer bounds; stock gas path feasibility and revm replay corroborated 301,812 reference and 47,650 candidate worst-case gas. Corpus gas 47,650. The final report explicitly sets official_equivalence, official_acceptance and submission_ready to false.
- [Reproduction source and workflow](https://github.com/pawansatoshi/GenLayer-Agent/tree/56d5096e95879b136f2f16a5999dac0a6483b5c7).

## Proposed direction for review

Consider compositional certificates for guarded packed arithmetic, using the above case as a reproducible test of the approach. The current prototype is restricted to reviewed runtime hashes and is not a general verifier. A production mechanism would require a separately reviewed sound proof calculus, exact bytecode-to-expression linkage, complete path coverage, explicit domain and guard obligations, and independent validation of every certificate inference. A hash match alone, a contributor assertion, sample agreement, or a previously successful CI run is not evidence of equivalence. A failed or unknown obligation must retain the normal fail-closed behavior. The existing gas measurement and concrete replay requirements should remain unchanged.

Suggested review gates: audit the restricted EVM semantics and calldata assumptions; prove the generic lane/carry identities; verify coverage and guard implication; test correct and intentionally incorrect cases including overlap and carry boundary cases; require maintainer-controlled CI and ordinary hosted preflight. We seek maintainer guidance on whether such a certificate mechanism is desirable before proposing integration. No exception to the equivalence theorem or reward process is requested.
