# Local submission check

The current checkout at b74fe5c1454dfd63050b40d5a04358626f3e1f57 passed gate.py and the full local pnp check using the pinned compiler, Z3 and Anvil. The 72,404 frontier, 3,000 step and 69,404 cutoff are observations at the time of the check. The packaged runtime is 979 bytes and measured 69,381. See pnp-local.json for local output with raw witness calldata replaced by digests and the submission SHA-256 appended. Optional model metadata was omitted. The report is not a hosted decision.

The two proposed files relative to the upstream research branch at 14a3cabccf40c39c648f8f01af7cb75842860018 are

| Copy from this folder | Destination |
|---|---|
| pass1.json | research/artifacts/agent698-falcon-window-69381.json |
| submission.json | research/submissions/agent698-falcon-window-69381.json |

Run pnp check on the submission path. The generator reference identifies the exact source commit before this packaging step. The runtime and source remain unchanged.

Run python supplement.py in the same environment as the README. The original 262 scalar vectors, three ABI cases, and 768 threshold and invalid-input cases all passed using eth_call on disposable Anvil with in-memory state overrides. This is a separate test adapter. No official files or proof conditions were modified. No persistent deployment or real account is involved.
