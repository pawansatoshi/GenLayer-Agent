# Falcon preflight readiness, 15 December 2026

**Hold submission.** The fastest measured implementation remains Complement Pair (14,338 gas, 945 bytes). Its earlier stock proof was inconclusive. No new implementation satisfies both full equivalence and qualification. Keep the previous research and GF128 intact.

| File | Worst gas = Anvil replay | Bytes | Local verification |
|---|---:|---:|---|
| 0 | 70,441 | 931 | Passed, 1,037 above cutoff |
| subx | 68,137 | 937 | Local memory stop, 142 s |
| sub | 67,561 | 931 | Local memory stop, 146 s |
| isox | 68,713 | 943 | Local memory stop, 146 s |
| iso | 68,137 | 937 | Local memory stop, 137 s |
| sp0x | 64,125 | 879 | Local memory stop, 148 s |
| sp0 | 63,261 | 870 | Local memory stop, 169 s |

All seven passed pinned recompilation, 20 public cases, 37 extended cases, 143 prior cases and independent worst-gas replay. See ledger.json for source, runtime and witness SHA-256, plus the control proof with calldata replaced by digests. Measurements are local. No new hosted CI results or approvals. Memory stops reflect a local observer sending TERM on a sample over 6 GiB RSS. They do not diagnose the [earlier hosted SIGKILL](https://github.com/MuncleUscles/pq-ratchets/actions/runs/49345183375/job/151850953157).

## Arithmetic and decision

Start from the [scalar schedules](../falcon-stock-proof/README.md). In 0, omit the preliminary high-bit mask on h and s1. Any high bit already forces rejection by raw OR. Otherwise each 16-bit digit plus 20,479 is at most 53,246 so no interdigit carry can occur. The high bit is set precisely for x >= 12,289. This saves 576 gas versus the previous 71,017 control while keeping all scalar squares.

In sub, broadcast q = 12,289 across all 16 lanes and subtract the entire s1 word before storing. Canonical digits give q−x in [1,q] without borrows. Invalid words can borrow but the unmodified raw guard forces a revert first. In iso, subtract low 15-bit digits from a broadcast of q+32,768 and mask again. Each temporary is in [12,290,45,057], preventing borrow even on malformed words. The x suffix retains preliminary guard masking. In sp0 and sp0x, branch on the packed s2 guard after the mandatory h and s1 revert check and return false on invalid s2. This costs 14 gas over the corresponding branchless version. Canonical inputs retain the inclusive bound 34,034,726 and total at most 1024 × 6144². No opcode or checker changes.

## Slot and proof are separate

The [cap notice](https://github.com/MuncleUscles/pq-ratchets/pull/495#issuecomment-7719420869) specifies one open slot. At inspection, [#107](https://github.com/MuncleUscles/pq-ratchets/pull/107) had an earlier 197,403 result and no public claim comment. The [evidence snapshot](https://github.com/MuncleUscles/pq-ratchets/blob/73d0c99896d1fef08f573e88729eb1894ec7174f/index.json) has no entry for 107 or 495. It credits [#152](https://github.com/MuncleUscles/pq-ratchets/pull/152) at 25,710 for LeanPCS and [#219](https://github.com/MuncleUscles/pq-ratchets/pull/219) at 72,404 for Falcon. Recheck live eligibility before any action. Freeing a slot alone cannot establish equivalence.

## Reproduction

Use the [previous environment instructions](../falcon-stock-proof/README.md) including its PYTHONPATH, clean checker, temporary test module and tool pins. From this directory run

```bash
python generate.py
python test_gate.py
python ../falcon-stock-proof/replay.py 0.json subx.json sub.json isox.json iso.json sp0x.json sp0.json
python gate.py 0.json 72404
```

The last command invokes unmodified verify_bytes, independently replays the gas witness and regressions, and compares the two identities. It should exit 1 with only qualification failing for this control. The second argument is the current credited best, not the cutoff. Refresh it from public evidence for a new review. The gate runs locally without submitting. Resource-intensive proof calls should be run individually. The earlier competition target 3,460 also lies below the track's 4,000 floor.

On 15 December at 02:54:43 UTC, the owner-authorized closure of #107 freed the only slot. A fresh GitHub search returned zero open pawansatoshi PRs on pq-ratchets. No reservation mechanism is assumed. Leave #495 closed while proof or qualification is missing.
