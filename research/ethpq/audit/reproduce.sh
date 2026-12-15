#!/usr/bin/env bash
# Run from the repository root. This only fetches pinned public inputs.
set -euo pipefail
case "${1:-}" in gf|fal|paired|control|diagonals) name=$1 ;; *) echo "expected gf, paired, control, fal, or diagonals" >&2; exit 2 ;; esac
case "${2:-}" in ""|--export) ;; *) exit 2 ;; esac
base="$(mktemp -d)"
trap 'rm -rf -- "$base"' EXIT
mkdir "$base"/{hist,input,checker}
image=ghcr.io/muncleuscles/open-math-ratchet-v1@sha256:71dc4879cd4f5615ee540b8b24b3653e59b26a71decb982d15d7528c8ccdaf10
pin=3e136388c6775347cad173285e263603fd65aea3
history=89bb261f37ff363c83079766bfbfb97c68d2401a
git -C "$base/checker" init -q
git -C "$base/checker" fetch --quiet --depth=1 https://github.com/MuncleUscles/pnp.fun.git "$pin"
test "$(git -C "$base/checker" rev-parse "$pin:ratchet")" = 9b59c25b7346abda5f55ba26f279c5a58105e25b
git -C "$base/checker" checkout -q "$pin" -- ratchet
fetch_public() {
  curl --silent --show-error --fail --location --retry 2 --max-time 45 --proto '=https' --proto-redir '=https' \
    "https://raw.githubusercontent.com/pawansatoshi/$1" -o "$base/$2"
}
for module in falcon_sparse_composition falcon_sparse_square_screen falcon_reference_link falcon_all_length_bridge; do
  fetch_public "GenLayer-Agent/$history/research/ethpq/$module.py" "hist/$module.py"
done
fetch_public pq-ratchets/fe8331b051dfc1b027136e5e1410af9c7b9e707c/research/artifacts/agent698-gf128-sparse-karatsuba-9687.json input/gf-artifacts.json
fetch_public pq-ratchets/59f54dbf3fd4eff0b449f3db9de8861a16e370c5/research/artifacts/agent698-falcon-sparse-square-47650.json input/fal-artifacts.json
(cd "$base" && sha256sum --check --strict --quiet - <<'SUMS'
aa14046a0ea762606625e0b1f649d0527d98d889dd71d2dcc22ed79139e77e04  hist/falcon_sparse_composition.py
b95caf4611fd4e9cc16a8ac4723c524c467fa29a587752b61ad8dd2aa1b444af  hist/falcon_sparse_square_screen.py
8e7a36f85103b92fe8133fa5c67071d0129d8f5e78fd72c47650dc90cfec804c  hist/falcon_reference_link.py
5cb634f849f7f312919a6d27237aa7d6b34c64f8d3a7d554ed70dcb94bdd69c6  hist/falcon_all_length_bridge.py
2c06d28d39c111973f403a4445574399e7b16582773f48ffd6cd1b60debd5e8c  input/gf-artifacts.json
a5ecccf66e9dd5cefa7cd5f5dd612d12d12035bbdc70bdfdff75222aeeb91c11  input/fal-artifacts.json
SUMS
)
mkdir "$base/audit"
cp research/ethpq/audit/*.{py,yul} "$base/audit/"
chmod -R a+rX "$base"/{hist,input,audit,checker/ratchet}
docker pull --platform linux/amd64 "$image" >&2
timeout --kill-after=10s 1000s docker run --rm --pull=never --platform linux/amd64 --network none --read-only \
  --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
  --cpus 2 --memory 6g --memory-swap 6g --pids-limit 128 --tmpfs /tmp:rw,noexec,nosuid,nodev,size=256m,mode=1777 \
  -e HOME=/tmp -e PYTHONHASHSEED=0 -e PYTHONPATH=/trusted:/hist \
  -v "$base/checker/ratchet:/trusted/ratchet:ro" -v "$base/hist:/hist:ro" \
  -v "$base/input:/input:ro" -v "$base/audit:/audit:ro" \
  "$image" python3 -B -u /audit/audit.py "$name" ${2:+"$2"}
