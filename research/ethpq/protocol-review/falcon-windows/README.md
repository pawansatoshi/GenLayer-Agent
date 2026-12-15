# Falcon normalization with program-counter memory windows

This follows the [70,441 gas control](../falcon-ready/README.md). Select pass1 for preflight review. It saves 3,023 gas over [#219](https://github.com/MuncleUscles/pq-ratchets/pull/219) and clears the 69,404 cutoff by 23 gas. Keep [Complement Pair](../falcon-finalist/README.md) as the faster 14,338 research result, with unresolved equivalence. No official approval is implied.

| Build | Worst gas and replay | Bytes | Local stock proof |
|---|---:|---:|---|
| window | 69,921 | 898 | Passed |
| pc | 69,628 | 909 | Not run |
| pc2 | 69,564 | 916 | Local memory stop after 132 seconds |
| pass1 | 69,381 | 979 | Passed |

Each build passed source recompilation and 20 public, 37 extended and 143 historical cases. The ledger stores proof reports with witness calldata replaced by SHA-256 digests. Gas witnesses may differ between invocations. The checker and opcode rules are unchanged. These runs were local. No new CI or hosted verdict is claimed.

## Design and bounds

Use the scalar memory-window approach of #219 and the same centered squares as the preceding control. Initialize memory with a zero word at 6112. Its end is 6144 and all subsequent accesses stay below that boundary. MSIZE consequently supplies the half-modulus floor for all 1,024 comparisons. The one-time expansion costs 648 gas. MSIZE costs one less than DUP, saving 1,024 gas before expansion and setup. The window variant also changes s2 batching to 8 + 8.

In pass1, solc emits a 28-byte ABI prefix. PC at each selected instruction is a compile-time address. The generator checks the resulting block and binary. The first input is stored at 141 and the hash at 30. The first s1 lane read uses PC = 167 for coefficient 13. The hash window begins after 30 zero bytes, so MLOAD at zero yields just its leading coefficient. Word ranges are disjoint, including the 30-byte zero margins. The order of the 16 scalar squares does not change the sum. A fixed-width pointer push aligns a shift instruction's operand with PC = 240. No calldata value controls the instruction layout.

The key change from pc2 is a pair of single-byte opcodes, PC and MLOAD, repeated 13 times immediately after PC and MSTORE. If the store address is p, loads read p+2 through p+26 at stride two. Each unshifted word W has form x·2^240+t with 0 ≤ t < 2^240. Therefore W > q·2^240−1 iff x ≥ q, even with arbitrary trailing bytes. Compare the unshifted windows in a batch before shifting each for its square. This keeps the two-byte stride. The three remaining indices 0, 14 and 15 use ordinary scalar tests. The first three deep squares use literal −q when the stack depth would exceed DUP16.

For canonical h,s1, ADDMOD(h,q−s1,q) lies in [0,12288]. Subtract q exactly for residues above 6144. EVM multiplication of a negative residue modulo 2^256 produces its ordinary square because each canonical square is at most 6144². The sum is at most 1024×6144². The ABI rejects short data, wrong selector or nonzero value. Raw word OR biased word catches a set bit 15 or a low digit above 12288 after adding 20479. In the absence of any high bit no lane carries. Invalid h or s1 reverts first. Invalid s2 returns false. A canonical sum equal to 34034726 passes.

## Reproduction

Use the pinned [environment and temporary tests](../falcon-stock-proof/README.md). Run from this directory with that PYTHONPATH and the two binary variables.

```bash
python scalar.py
python ../falcon-stock-proof/replay.py window.json pc.json pc2.json pass1.json
python ../falcon-ready/gate.py pass1.json 72404
```

Refresh the credited frontier and intake status before any submission. A 24-gas improvement by the incumbent would erase the current margin. The floor remains 4,000 gas.

The measurement checkout was 93453dc4681cf70f8fb83032771a85e4643129d1. The refreshed client pin b74fe5c1454dfd63050b40d5a04358626f3e1f57 has the identical ratchet tree 9b59c25b7346abda5f55ba26f279c5a58105e25b and the same tool image recipe.
