"""Read-only eligibility snapshot. Does not handle accounts, keys or transactions."""
from datetime import UTC, datetime
import json
import re
from types import SimpleNamespace
from urllib.request import urlopen

from genlayer_py.chains import studionet
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import TransactionHashVariant

LEDGER = "0xb8b9102Db3777C43113046E4470e33e5fa358A53"
PIN = "3e136388c6775347cad173285e263603fd65aea3"
EXPECTED = {
    "leanpcs-gf128-mulfield-coset8-evm":
        (2048, 1600, 3000, "3f4bcac282d3e15c1923d9ebf4ff39a1c634d3b379bebbcfbfd06653b8b5da53"),
    "ethfalcon-normalize512-evm":
        (989, 3000, 4000, "99c5dfc041b2722d803f5b09a537da8b41e31314556b12ce9bc8b03cded1593c"),
}


def get(url):
    with urlopen(url, timeout=30) as response:
        return json.load(response)


def main():
    catalog = get("https://pnp.fun/ethereum-pq/bounties.json")["ratchets"]
    config = get("https://raw.githubusercontent.com/MuncleUscles/pq-ratchets/main/.open-math/open.json")
    if (catalog["ledger"] != LEDGER or catalog["chainId"] != studionet.id or studionet.id != 61999
            or catalog["status"] != "live" or config["id"] != catalog["track"] or config["id"] != "pq-ratchets"
            or studionet.rpc_urls["default"]["http"] != ["https://studio.genlayer.com/api"]):
        raise ValueError("Review changed deployment")
    if config["protocol"]["commit"] != PIN:
        raise ValueError("Compare updated checker, toolchain and targets before using these measurements")
    client = GenLayerClient(studionet)
    rows = []
    for target, (size, step, floor, digest) in EXPECTED.items():
        entries = [v for v in catalog["targets"] if v["id"] == target]
        if (len(entries) != 1 or entries[0].get("status", "live") not in ("live", "active", "open")
                or entries[0]["maxCodesize"] != size or not entries[0]["requireSource"]):
            raise ValueError("Review changed catalog")
        row = client.read_contract(LEDGER, "get_ratchet", args=[target],
                                   account=SimpleNamespace(address=LEDGER),
                                   transaction_hash_variant=TransactionHashVariant.LATEST_FINAL)
        best = row["best_metric"]
        if (row["id"] != target or row["checker"] != "evm-equivalence-v1"
                or row["metric"] != "exec_gas" or row["direction"] != "minimize"
                or row["hard_bound"] != floor or row["min_step_delta"] != step
                or row["reference_hash"] != digest or type(best) is not int
                or not floor <= best <= row["baseline_value"]
                or not re.fullmatch(r"pr-[1-9][0-9]*-[0-9a-f]{12}-[0-9a-f]{12}", row["best_record"])):
            raise ValueError("Review changed or invalid ledger record")
        rows.append(dict(record=row, cutoff=best-step, max_bytes=size, observed_at=datetime.now(UTC).isoformat()))
    print(json.dumps(dict(view="latest-final", ledger=LEDGER, chain=61999, protocol=PIN, targets=rows),
                     sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
