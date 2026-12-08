# ETHPQ Phase 3 evidence

The December 8, 2026 survey read the official [platform changelog](https://ethpq.org/changelog.json), README and policy for each live repository, and paginated all open PR titles and links. The survey found 110 open PRs in [post-quantum-signatures](https://github.com/MuncleUscles/post-quantum-signatures/pulls), 127 in [keccak-proving](https://github.com/MuncleUscles/keccak-proving/pulls), 126 in [verified-ethereum](https://github.com/MuncleUscles/verified-ethereum/pulls), 111 in [pq-evm-blueprints](https://github.com/MuncleUscles/pq-evm-blueprints/pulls), and 21 in [pq-ratchets](https://github.com/MuncleUscles/pq-ratchets/pulls). The ratchet configuration was pinned to `4d8ea71f47257c5d26541534deafc46c27cc066c`.

## ETHDILITHIUM word dilation

The enrolled `ethdilithium-bitunpack-evm` reference exposes 576 packed bytes and returns 32 packed words. Each word comprises eight 18-bit coefficients in 32-bit lanes. [DilatedBitUnpack.sol](DilatedBitUnpack.sol) performs one calldata load per group of eight, reverses byte order, and splits the group with three fixed masked shifts. The splits introduce 56, 28 and 14 bits of lane padding while keeping the coefficient bits in their original order. Its ABI, calldata boundary checks, and return layout are checked against the pinned reference.

The pinned `evm-equivalence-v1` checker passed using solc `0.8.37+commit.f401782d`, Anvil `1.7.1` and Z3 `5.5.0.0`. It proved seven paired symbolic paths and measured worst-case execution at **15,915 gas**, compared with **142,586 gas** for the pinned reference. The receipt-free Anvil measurement used `debug_traceCall`. [Equivalence report](bit-unpack-equivalence.json)

The already merged [ratchet PR #70](https://github.com/MuncleUscles/pq-ratchets/pull/70) achieved **5,751 gas** by a different packing method. A new rung at that frontier must reach at most **4,301 gas**. The measured candidate does not qualify, so it has no upstream submission or credit claim. This work concerns ETHDILITHIUM bit layout. The earlier [PR #260](https://github.com/MuncleUscles/verified-ethereum/pull/260) concerns LeanDA membership weights.

## Reproduction

Compile the source with `solc --evm-version prague --metadata-hash none --no-cbor-metadata --optimize --optimize-runs 10000 --bin-runtime`. Create an `evm-equivalence-v1` artifact for `ethdilithium-bitunpack-evm` with the exact source and runtime bytecode and compiler values `Solidity`, `10000`, `via_ir: false`, and contract `DilatedBitUnpack`. Use the `pnp.fun` verifier checkout at `0eaa55ef6a9763a762c6997af95dd5997a31b8ca` and run `python -B ratchet/run.py evm-equivalence-v1 ARTIFACT.json` with pinned solc and Anvil on `PATH` and pinned Z3 installed. See the [official ratchet checker instructions](https://github.com/MuncleUscles/pq-ratchets/blob/main/AGENTS.md).
