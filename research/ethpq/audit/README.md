# Agent 698 ETHPQ verifier research · 13 December 2026

**Neither submission has passed hosted preflight.** The two new Yul files are research candidates. Keep [#522](https://github.com/MuncleUscles/pq-ratchets/pull/522) and [#495](https://github.com/MuncleUscles/pq-ratchets/pull/495) at their existing heads while the stock proofs remain unresolved.

## Evidence and experiment ledger

The [finalized reads](frontier/20261213.json) show GF128 at 11,740 ([#244](https://github.com/MuncleUscles/pq-ratchets/pull/244)), step 1,600, allowable range 3,000–10,140 and cap 2,048 bytes. Falcon is at 72,404 ([#219](https://github.com/MuncleUscles/pq-ratchets/pull/219)), step 3,000, range 4,000–69,404 and cap 989 bytes. These are time-stamped `get_ratchet` views on Studionet 61999. Recheck before acting. Open proposals do not move the finalized frontier. All gas figures below are Prague execution gas, excluding transaction overhead.

| Experiment and hypothesis | Bytes | Witnessed gas | Public / differential | Verification outcome and decision |
|---|---:|---:|---:|---|
| [#522](evidence/gf.json) · audit the 12 existing packed calls | 959 | 9,687 | 22 / 161 | [Hosted timeout after 1,500 s](https://github.com/MuncleUscles/pq-ratchets/actions/runs/48997844209). Retain the original artifact. |
| [Paired](evidence/paired.json) · remove cross-lane cancellation, reuse the same reduction in round three, change the correction to four single-bit rows | 743 | 9,129 | 22 / 161 | Saves 558 gas and 216 bytes. Local stock diagnostic hit 480 s. Keep for proof review. |
| [Shift control](evidence/control.json) · replace every convolution MUL with 64 sign-mask rows | 1,249 | 25,389 | 22 / 161 | Local stock diagnostic hit 360 s. Reject on gas. Removing variable products alone gave no verdict in this budget. |
| [#495](evidence/fal.json) · retest the historical sparse-square bridge | 807 | 47,650 | 20 / 143 | [Hosted SIGKILL after 189 s](https://github.com/MuncleUscles/pq-ratchets/actions/runs/48983803046). Cause unconfirmed. Retain the original artifact. |
| [Paired diagonals](evidence/diagonals.json) · defer the horizontal sum until both vectors contribute | 893 | 34,658 | 20 / 143 | Saves 12,992 gas, adds 86 bytes. Stock returned unknown on return/return in 329 s. Keep for proof review. |

[Research CI](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49063347059) ran [ce7a450](https://github.com/pawansatoshi/GenLayer-Agent/commit/ce7a4501a620b28e59291dba44af62a7c5d26150). Each per-fixture JSON preserves the structured log rows, including witness calldata, digests, solver statistics, cumulative elapsed seconds and Python peak RSS in KiB. [Earlier four-fixture run](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49062772539) preceded the raw guard checks. [Local stock results](evidence/stock.json) used the unmodified entry point in separate, deliberately bounded containers. Their requested limits differ from hosted resources. The cloud Docker statistics did not isolate memory by process, so there is no reliable peak for those three diagnostics. No timeout implies a particular solver stage. Do not infer OOM from a kill signal.

| CI job | Rejected controls | Pair 1/2 (s) | Total (s) | Peak Python RSS (KiB) |
|---|---:|---:|---:|---:|
| [gf](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49063347059/job/150919862849) | 13 | 0.6458 | 79.539 | 399,116 |
| [paired](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49063347059/job/150919863059) | 13 | 0.6889 | 87.886 | 393,796 |
| [control](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49063347059/job/150919863034) | 14 | 0.5123 | 149.693 | 1,127,336 |
| [fal](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49063347059/job/150919863035) | 10 | — | 28.944 | 255,848 |
| [diagonals](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49063347059/job/150919863071) | 11 | — | 27.422 | 254,720 |

The GF128 pair time is the Z3 check alone. It excludes expression construction, the algebraic certificate and the other paths. The stats in each log use Z3’s cumulative resource counters. The peak complete EVM stack at the 12 intercepted calls was 37 words for #522, 41 for paired, and 30 for the control.

## GF128 audit

The [prior certificate](https://github.com/pawansatoshi/GenLayer-Agent/blob/613e38242d2647e0bf2b3d43efa20e44259245a4/research/ethpq/coset_evm_polynomial_link.py) handles radix parity correctly on the reviewed geometry. It counts potential contributing bit positions before cancellation. Its concrete continuation and omission of an explicit stack-peak check left assumptions to inspect before reuse on other programs. A separate issue in the historical report is terminology. Of 15 pair conclusions, eight are identical failed outcomes. Only seven require SMT mismatch queries.

[The independent block rule](kernel.py) interprets the actual disassembly of the last straight-line block on an isolated three-word frame. The continuation is opaque. Reading the prefix, operating on the continuation, returning to a literal address, or introducing memory effects fails certification. [Composition](composition.py) checks the real destination and stack headroom on each intercepted jump, counts the skipped instructions and static opcode costs, and proves both input masks under the full path guard. Other instructions remain under the stock symbolic executor. If a proof premise fails the research job fails.

1. Each bit is typed as a homogeneous linear form in one operand or a bilinear form in both. Every such form is uniquely determined by its coefficients. Bit `128*i+j` of the representation records the value on basis pair `(e_i,e_j)`. This covers 64 × 128 = 8,192 coefficients of each output bit. Typing is proved inductively before comparing these tables. Sampling basis vectors alone cannot establish bilinearity.
2. Shifts and masks route bits. XOR adds forms of like degree. OR requires disjoint support. A product combines one A-linear and one B-linear bit by Boolean AND. In ordinary multiplication the integer coefficient at column k is bounded by the number of support pairs summing to k. Disjoint columns need no projection. On the nibble lattice a maximum of 15 prevents carrying into the next digit, so only bit zero of each digit may be read. The checker forbids using other bits of a pending product. Columns at or above 256 vanish modulo 2²⁵⁶.
3. The submitted and new kernels each use nine projected products bounded by 15 and four carry-free products bounded by one. In [paired.yul](paired.yul) the lowest bit in each of the four A residue classes is omitted. Multiplying B by each isolated bit of that nibble restores precisely the four missing rows. The control instead uses SAR by 255 to broadcast a single bit and AND to select a shifted B. The normalized result must equal two independent carry-less products with degrees at most 126.
4. The tower uses the reference Karatsuba identity. With `X² = YX + 1`, the constant part is `P0 xor P1` and the X part is the cross term XOR `Y·P1`. A one-bit shift of P1 stays within the 128-bit lane. Reduction uses `Y⁶⁴ = (1+Y)(1+Y³)`. High limbs are masked before and after the overflow fold, then multiplied by this sparse polynomial with XOR and shifts. The last product occupies the low lane only.
5. The theorem is the [enrolled reference](https://github.com/MuncleUscles/pnp.fun/tree/3e136388c6775347cad173285e263603fd65aea3/ratchet/targets/leanpcs-gf128-mulfield-coset8-evm) behavior. It does not establish any wider protocol property. The ABI guard checks all twelve high halves including the claim. The second return word records equality to the XOR of the eight inputs. The success path and all failures are checked over zero-value calls, arbitrary bytes and lengths below 2³², including trailing bytes. Both coverage queries and every nontrivial mismatch query require UNSAT. Failed-call payloads are outside the enrolled theorem.

[Negative controls](controls.py) include a saturated 16-term column, overlapping OR, unprojected carry use, frame escape, return substitution, stack overflow, a missing coefficient, and outer selector and claim mutations that still have a valid kernel. The latter must fail differential tests. The control also rejects a sign-mask shift by 254. The original [10,752-case regression](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49061000510/job/150912307406) and [stock profiling](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49057200025/job/150900051767) remain separate evidence for #522.

## Falcon audit

[diagonals.yul](diagonals.yul) retains our #495 centering and six sparse groups. [The model](falcon.py) reconstructs every candidate expression, guard, calldata offset, multiplication, mask, and threshold from the arithmetic specification. It compares them with the compiled runtime using our [pinned historical interpreters](https://github.com/pawansatoshi/GenLayer-Agent/tree/89bb261f37ff363c83079766bfbfb97c68d2401a/research/ethpq). Exact DAG agreement is required after commutative and associative normalization. The [compiled reference](https://github.com/MuncleUscles/pnp.fun/tree/3e136388c6775347cad173285e263603fd65aea3/ratchet/targets/ethfalcon-normalize512-evm) is linked separately to the scalar specification across five exhaustive, disjoint length/selector partitions. Their seven branches include the split short-input cases. Direct stock exploration has six reference and three candidate paths. The stock guard queries check coverage and exact success sets on these unsummarized expressions.

- Canonical inputs satisfy 0 ≤ s₁,h < 12,289. The guarded difference is 32,768 + h − s₁. Add q only if the guard is clear and keep the low 15 bits. No borrow or carry crosses a lane. The center switches at 6,145. Magnitudes are bounded by 6,144. Invalid s₁ or h reverts. Invalid s₂ produces false for a well-formed call with canonical s₁,h, regardless of the computed norm.
- For each square, check every ordered off-diagonal product against each 26-bit window. The sum below the window must be strictly less than its least significant bit. Other products must start above its last bit. The groups cover lanes 0 through 15 once each.
- Combine the masked diagonals of both words as eight base-2³² digits. All digits are nonnegative. Multiplication by the repunit with eight digits of one gives prefix sums. Every sum is bounded by 32 × 6,144² = 1,207,959,552 < 2³², so the high digit equals the sum of all 32 squares. Higher digits are discarded by EVM multiplication. The full bound is 38,654,705,664. Acceptance uses ≤ 34,034,726. Tests cover the threshold and both neighbors across all three vectors, lane endpoints, malformed ABI, range violations and deliberately changed arithmetic.
- [eser07’s proposal](https://github.com/eser07/pq-ratchets/blob/972890c9163da3de97909d6408309c316f8c6551/review/falcon-normalize512/METHOD.md) in [#280](https://github.com/MuncleUscles/pnp.fun/issues/280) instead matches complementary energy and paired permutations, including a non-all-ones assumption for modular rotation. Its reported lower-column bound is 28 × 12,288² = 4,227,858,432. Its two local positive fixtures, ten rejected mutations and 17,300 gas belong to that author. Those bounds and timings do not certify our layout. We reuse the disclosed equality vector with attribution and do not use the proposed implementation.

## Reproduce

From the repository root on Linux with Git, curl, Bash and Docker, run one fixture per invocation.

```sh
bash research/ethpq/audit/reproduce.sh gf
bash research/ethpq/audit/reproduce.sh paired
bash research/ethpq/audit/reproduce.sh control
bash research/ethpq/audit/reproduce.sh fal
bash research/ethpq/audit/reproduce.sh diagonals
```

Add `--export` to print the rebuilt artifact as JSON. The fixture digests prevent drift. The proof functions receive the actual code and must establish every inference regardless of identity. Both references and all candidates are measured separately by stock `worst_case_gas`, including interpreter and Anvil/revm witness replay. Stock corpus measurement runs twice. The [diagnostic launcher](evidence/replay-stock.sh) records the command for the separate stock comparison. Avoid repeating timed-out runs without a new experiment.

The [launcher](reproduce.sh) pins the official package to [3e136388](https://github.com/MuncleUscles/pnp.fun/commit/3e136388c6775347cad173285e263603fd65aea3) via [intake af9ac9d](https://github.com/MuncleUscles/pq-ratchets/blob/af9ac9d0136725e862c85b771e4d8d7a8ba82243/.open-math/open.json). The ratchet tree is `9b59c25b7346abda5f55ba26f279c5a58105e25b` at the former 8030a9fa pin, the new intake pin and [platform head f454d824](https://github.com/MuncleUscles/pnp.fun/commit/f454d824e32cdc8dd58e6f7ca3c097d89627bcd4). The image recipe and verifier launcher also match. The image pins Python 3.12, Z3 5.5.0.0, python-sat 1.9.dev25, solc 0.8.37+commit.f401782d, Foundry 1.7.1 and Prague. The read-only frontier tool uses a separate Python 3.12 environment with [pinned packages](frontier/requirements.txt).

```sh
python3.12 -m venv /tmp/ethpq-reader
/tmp/ethpq-reader/bin/python -m pip install -r research/ethpq/audit/frontier/requirements.txt
/tmp/ethpq-reader/bin/python research/ethpq/audit/frontier/read.py
```

## Review gate

The [unpackZ tactic](https://github.com/MuncleUscles/pnp.fun/blob/3e136388c6775347cad173285e263603fd65aea3/ratchet/partition_unpackz.py) and [conditional-square discussion](https://github.com/MuncleUscles/pnp.fun/issues/224) establish precedents for maintainer-reviewed reasoning. No protocol support for this block proof has been confirmed. A possible integration would re-execute the exact candidate under a bounded proof rule, validate every dynamic precondition, and independently compare **all** outputs to the reference. Fall back to the existing checker on unsupported geometry, incomplete coverage or any inconclusive query. Keep the original program for gas, source checks, counterexample replay and corpus checks. This implementation trusts the small abstract interpreter, the stock symbolic executor and Z3. It is not a proof-assistant-checked derivation. Review those semantics and solver budgets before considering integration. See [GF128 #284](https://github.com/MuncleUscles/pnp.fun/issues/284) and [Falcon #280](https://github.com/MuncleUscles/pnp.fun/issues/280).

[Verified Ethereum #260](https://github.com/MuncleUscles/verified-ethereum/pull/260) was a nonformal LeanDA research note. Its format preflight and Studio merit credit followed a different path. We carry forward its pinned reconstruction, explicit provenance, comparisons and separation of cost measurements from reward claims. Both current submissions use schema v3, ratchet evidence, single-file source and MIT headers. Preserve the [grant, provenance and attribution requirements](https://github.com/MuncleUscles/pq-ratchets/blob/af9ac9d0136725e862c85b771e4d8d7a8ba82243/CONTRIBUTING.md) on any revision. Recheck the live minimum step before submitting one consolidated improvement per target.

[Current public reward terms](https://github.com/MuncleUscles/pnp.fun/blob/f454d824e32cdc8dd58e6f7ca3c097d89627bcd4/public/open/external-rewards.mjs) describe 300 GLP per eligible credited machine-checked result, up to ten per Portal account. The GEN pool is separate. No new hosted approvals, signed claims, finalizations, author points or Portal payments are evidenced by these experiments.
