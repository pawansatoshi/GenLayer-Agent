# Packed Scalar-8: independent lane lemmas (research only)

Candidate source SHA-256: `a2b1b3a38bbc6549cdc3054cc7563132535fec8da08012de5d1c8babb82411e1`.
Screened bytecode SHA-256: `2c97c95dbd5b60179b2b12c510d482526bb234b5f9adc09d4686adf58de6bb98`.

The full official checker OOMed at 12 GiB. This note gives a separate proof decomposition, not a change to the checker, an official EVM verdict, or a reward claim. The three scalar bit-vector counterexample queries below were run independently with the locally available libz3 and returned UNSAT, UNSAT, UNSAT. This is not the official pinned toolchain.

## Lifting argument to packed lanes

Let B=65536, q=12289, G=32768, L=32767. A word is sixteen radix-B digits. For a raw 16-bit digit x, (x & L) + 20479 <= 53246 < B, so the packed range-test addition never propagates into its neighbor. Bit 15 of x OR that sum is set exactly when x >= q (first SMT lemma).

For canonical h,s in [0,12288], (h OR G)-s is between 20480 and 45056 in each lane. No borrow crosses a lane. Its high bit is clear exactly for h<s. The selected addition of q fits inside each lane; the corrected value is between 32768 and 45056. Masking by L gives the canonical modular difference (second lemma). Multiplication of a packed vector of one-bit flags by q cannot overlap neighboring digits.

For canonical v in [0,12288], v+26623 <=38911 < B, and the high bit is set precisely for v>=6145. Multiplying the resulting one-bit flags by L produces independent selection masks. q-v is nonnegative in each lane, so the packed subtraction has no inter-lane borrow. The masked XOR selects the canonical magnitude (third lemma).

The compact square schedule visits lanes 0..7 then 8..15. Each square is at most 6144^2, and the 1024-term total is at most 38,654,705,664 < 2^36, so the EVM uint256 accumulation does not wrap for canonical inputs. For invalid h/s, the source reverts after the range aggregation; for invalid s2, the result is false when h/s are valid, independently of the computed norm. The reference ordering differs, but the canonical integer sum is associative and commutative.

## Reproduce local lane counterexample queries

Save the fenced block as `lane.smt2` and run `z3 lane.smt2`. Expected: three unsat results. These are scalar lemmas, not a proof of compiled EVM equivalence.

```smt2
(set-logic QF_BV)
(set-option :timeout 10000)
(declare-fun x () (_ BitVec 16))
(declare-fun h () (_ BitVec 16))
(declare-fun s () (_ BitVec 16))
(define-fun q () (_ BitVec 16) (_ bv12289 16))
(define-fun g () (_ BitVec 16) (_ bv32768 16))
(define-fun l () (_ BitVec 16) (_ bv32767 16))
(push)
(assert (distinct (not (= (bvand (bvor x (bvadd (bvand x l) (_ bv20479 16))) g) (_ bv0 16))) (bvuge x q)))
(check-sat)
(pop)
(push)
(assert (bvult h q)) (assert (bvult s q))
(define-fun d () (_ BitVec 16) (bvsub (bvor h g) s))
(define-fun got () (_ BitVec 16) (bvand (bvadd d (bvmul (bvlshr (bvand (bvnot d) g) (_ bv15 16)) q)) l))
(define-fun want () (_ BitVec 16) (ite (bvuge h s) (bvsub h s) (bvsub (bvadd h q) s)))
(assert (distinct got want))
(check-sat)
(pop)
(push)
(assert (bvult x q))
(define-fun m () (_ BitVec 16) (bvmul (bvlshr (bvand (bvadd x (_ bv26623 16)) g) (_ bv15 16)) l))
(define-fun mag () (_ BitVec 16) (bvxor x (bvand m (bvxor x (bvsub q x)))))
(assert (distinct mag (ite (bvugt x (_ bv6144 16)) (bvsub q x) x)))
(check-sat)
(pop)
```

## Remaining obligations

The source-level lifting argument needs independent review; no automatic link to the actual EVM symbolic terms has been established. The ABI behavior, all paths and output observables still need the official checker. A potential upstream normalization must be justified for the exact expressions and path constraints, including invalid inputs, with negative controls and reviewed soundness; it cannot simply assume canonical lanes everywhere. See https://github.com/MuncleUscles/pnp.fun/issues/280. No full-proof retries, submissions, or credit claims follow from this note.
