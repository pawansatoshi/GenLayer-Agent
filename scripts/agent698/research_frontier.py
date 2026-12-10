"""Observe the official finalized coset ratchet using its public view only."""

import json
import re
from datetime import UTC, datetime
from types import SimpleNamespace

TARGET = "leanpcs-gf128-mulfield-coset8-evm"
LEDGER = "0xb8b9102Db3777C43113046E4470e33e5fa358A53"
RECORD = re.compile(r"pr-([1-9][0-9]{0,5})-[0-9a-f]{12}-[0-9a-f]{12}")


def parse_ratchet(result):
    if not isinstance(result, dict):
        raise TypeError("Finalized ratchet evidence is invalid")
    pointer = result.get("best_record")
    record = RECORD.fullmatch(pointer) if isinstance(pointer, str) else None
    best, delta = result.get("best_metric"), result.get("min_step_delta")
    if (result.get("id") != TARGET or result.get("direction") != "minimize"
            or not record or type(best) is not int or type(delta) is not int or not 0 < delta < best < 1_000_000):
        raise ValueError("Finalized ratchet evidence is invalid")
    return {"scope": "latest-final", "target": TARGET, "best_gas": best, "min_step_delta": delta,
            "cutoff": best - delta, "upstream_pr": int(record[1]), "observed_at": datetime.now(UTC).isoformat()}


def main():
    from genlayer_py.chains import studionet
    from genlayer_py.client.genlayer_client import GenLayerClient
    from genlayer_py.types import TransactionHashVariant

    if studionet.id != 61999 or studionet.rpc_urls["default"]["http"] != ["https://studio.genlayer.com/api"]:
        raise SystemExit("Unexpected official Studio SDK configuration")
    result = GenLayerClient(studionet).read_contract(
        LEDGER, "get_ratchet", args=[TARGET], account=SimpleNamespace(address=LEDGER),
        transaction_hash_variant=TransactionHashVariant.LATEST_FINAL,
    )
    print(json.dumps(parse_ratchet(result)))


if __name__ == "__main__":
    main()
