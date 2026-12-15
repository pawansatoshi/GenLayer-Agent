# Falcon stock checker follow-up, 14–15 December 2026

Keep Complement Pair as the performance reference. No new candidate clears both the local proof and the 69,404 gas cutoff observed on 14 December. Recheck the live frontier before any submission.

| Artifact | Gas and replay | Bytes | Local stock equivalence |
|---|---:|---:|---|
| current (sibling finalist) | 14,338 | 945 | unknown on three path pairs |
| p0 | 63,247 | 858 | untested |
| p0x | 64,111 | 867 | no verdict recorded |
| 3 | 69,097 | 919 | unknown on return/return |
| 4x | 69,225 | 921 | no verdict recorded |
| 0x | 71,017 | 937 | passed, exceeds cutoff by 1,613 |

Each row passed source compilation, 20 official cases, 37 extended and 143 prior cases. Anvil replay confirmed each stock worst-case witness. The ledger records witness hashes for these runs. Solvers can select different witnesses with the same measured gas. Only 0x produced a complete local proof. Its report omits raw calldata and retains the digest. No CI run is claimed for these new variants.

[Hosted preflight](https://github.com/MuncleUscles/pq-ratchets/actions/runs/49345183375/job/151850953157) ended with SIGKILL. The separate local run returned unknown after 449 seconds. Neither result establishes a counterexample or an underlying cause for termination. [The bot closed #495](https://github.com/MuncleUscles/pq-ratchets/pull/495#issuecomment-7719420869) due to the open submission cap. Resolve proof and eligibility independently before reconsidering.

## Hypothesis and bounds

Keep the reference scalar squares and memory windows to reduce the solver's algebraic work. The numeric prefix counts lanes per 16 with biased reduction. For canonical h and s, t=h−s lies in [−12288,12288]. Subtracting 6144 from (t+18433) mod 12289 yields the unique centered representative. Other lanes use r=(t+12289) mod 12289 and subtract 12289 exactly when r>6144. A signed square computed modulo 2^256 is exact since each magnitude is at most 6144. The canonical sum is at most 1024×6144². Comparison is inclusive at 34034726.

For raw 16-bit lanes, OR the raw word with its biased version. A set top bit already proves invalidity. Otherwise adding 20479 produces no cross-lane carry and sets the top bit exactly at 12289 or above. The x suffix clears each high bit before adding, preventing carry even on invalid input. Either form preserves the aggregate invalid flag. The p variants apply this to s2 as well, replacing scalar comparisons. Invalid s2 forces false, while malformed input or noncanonical h or s reverts first. The scalar memory-window technique has prior art in [#219](https://github.com/MuncleUscles/pq-ratchets/pull/219).

## Reproduction

Use pnp.fun commit 93453dc4681cf70f8fb83032771a85e4643129d1 and its locked Python dependencies, solc 0.8.37+commit.f401782d and Anvil 1.7.1. Set RATCHET_SOLC and RATCHET_ANVIL to those executables and CHECKER to the clean checkout. Run from this directory. Only the temporary folder receives the tests-only patch.

```bash
set -eu
here=$PWD
tmp=$(mktemp -d)
(cd "$tmp" && git apply "$here/../falcon-boundary-corpus/tests-only.patch")
export PYTHONHASHSEED=0
export PYTHONPATH="$CHECKER:$tmp/tests:$here/../independent:$here/../falcon-80:$here/../../audit"
python scalar.py
cp ../falcon-finalist/complement-pair.json "$tmp/current.json"
python replay.py 0x.json 3.json 4x.json p0x.json p0.json "$tmp/current.json"
python proof.py 0x.json
# Run proof.py with individual other files separately. Expect substantial resource use.
```
