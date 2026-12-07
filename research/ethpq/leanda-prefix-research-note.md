# LeanDA membership weights: shared high-bit prefix evaluation

Status: candidate research note; not an accepted ETHPQ contribution. Do not claim GLP from this file.

## Scope and pinned sources

EIP-8479 draft, ethereum/EIPs PR #12604, head 6884a13b7afebc2fab68d6354964f06df53b80f4, EIPS/eip-8479.md: https://github.com/ethereum/EIPs/blob/6884a13b7afebc2fab68d6354964f06df53b80f4/EIPS/eip-8479.md (Guest Validation, Reed–Solomon Field and Challenge Derivation). Target: verified-ethereum Frontier #6. The draft defines fixed 262144-byte blobs, k=8192, 2k=16384 symbols, and two ordered field challenges shared across all blobs in a batch. This note studies the exact membership weight evaluation; it does not alter the guest predicate or claim an implementation refinement.

Related work: verified-ethereum PR #32 proves shared-challenge acceptance via batch syndrome rank; PR #217 audits the pinned EIP-8479/EIP-8288 interface and changes of parameters. Neither PR's description claims the prefix-sharing arithmetic count derived here. A search of open and historical PRs for LeanDA membership weights/precompute, membership vector, prefix reuse, and Reed Solomon product tree found no matching title or description. This is provisional novelty screening, not proof of novelty; compare full credited artifacts and open PRs before submitting. Do not duplicate a related result.

## Exact identity and proof

Let K be the specified GF(2^64) and F the specified quadratic extension. For 0 <= i < 2^14 let x_i=K(i). Let S_j be the F2-span of 1,t,...,t^(j-1); c_j=s_j(t^j), where s_0(X)=X and s_(j+1)(X)=s_j(X)(s_j(X)+c_j). Each s_j is additive by induction in characteristic two: the recurrence is s_j^2+c_j*s_j, a sum of additive maps. Its roots are exactly S_j, since the two cosets S_j and t^j+S_j give 2^(j+1) distinct roots of the monic polynomial of degree 2^(j+1). In particular c_j!=0.

For fixed challenge q in F define f_j(i)=1+q^(2^j)*s_j(x_i)/c_j, j=0,...,12. If i and i' have the same high bits (floor(i/2^j)=floor(i'/2^j)), x_i+x_i' lies in S_j. Additivity and vanishing imply f_j(i)=f_j(i'). Therefore one factor per high-bit prefix suffices.

Set A_12[p]=f_12(p*2^12), p=0,...,3. Descend j=11,...,0 with A_j[p]=A_(j+1)[floor(p/2)]*f_j(p*2^j), for p=0,...,2^(14-j)-1. By induction A_j[floor(i/2^j)] equals product of f_l(i) for l=j,...,12. In particular A_0[i] is exactly the reference membership weight for every i and every q. Thus for each blob, dotting its symbols with A_0 produces exactly the original residual. Retain both challenge tables and evaluate each blob/challenge residual independently; no aggregation of residuals or change to acceptance/soundness assumptions is proposed.

## Exact arithmetic counts

Count only extension-field multiplications combining the already computed factors, not squarings, factor generation, base-field inverses, scalar multiplications, memory, dot products, or Keccak. The reference product can skip multiplying its first factor by 1: 16384*12=196608 products per challenge. The shared tree uses 8+16+...+16384=32760 products, with 4 initial factors copied. Reduction: 83.3374% (163848 fewer) per challenge. There are 32764 unique factors versus 212992 reference factor instances. Since the EIP derives the same pair of challenges from the entire ordered commitment list, cache only within that batch and never across unrelated seeds. For six blobs, two challenges, naive independent reference weight evaluation takes 2*6*196608=2359296 factor-combining products; shared evaluation needs 65520. Dot products still require 2*6*16384=196608 symbol-weight multiplications. These are analytical counts, not measured prover cycles, gas or end-to-end speedups. For fairness, if reference already caches per-batch weights, the comparable factor-product reduction remains 83.3374%, not the six-blob comparison. Memory tradeoff and factor generation optimizations are outside the claimed count.

## Reproduction

Compile the companion file without NDEBUG: g++ -O2 -std=c++17 research/ethpq/leanda-prefix-check.cpp -o /tmp/leanda-prefix-check && /tmp/leanda-prefix-check

The exact GF(2^64) modulus reduction uses 0x1b; Y^2=tY+1 in characteristic two. It computes constants, checks inversion and compares every reference weight with every prefix weight for four deterministic challenges (zero, one and two nontrivial extension elements). Local execution returned four PASS lines, each covering 16384 weights and asserting 32760 shared products; 65536 equality checks total. Tests are corroboration; the universal identity is the mathematical induction above, not the finite test. Not a Lean six-checker verified theorem, not a measured gas/proving-cost benchmark, not a full production Rust refinement, not a new soundness theorem. Further source pin validation, official PNP record formatting and preflight, novelty assessment and a signed research PR are required before seeking credit.

## Submission readiness

The funded linked wallet is 0x804d703372A070525A8a8c633E98A87e2B52e3B4. No transaction, claim or PR was made by preparing this note. A research-note is not guaranteed credit; check per-account and per-track eligibility and the platform's current objective. An authorized fork of MuncleUscles/verified-ethereum with research branch and GitHub PR author access is required. Do not submit an unverified or duplicate note. No secret belongs in these files.
