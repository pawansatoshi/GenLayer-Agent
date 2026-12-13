#!/usr/bin/env bash
# Run at the root of GenLayer-Agent. Optional local protocol clone for offline testing.
set -euo pipefail
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
base="$PWD/research/ethpq"
pin=3e136388c6775347cad173285e263603fd65aea3
image=ghcr.io/muncleuscles/open-math-ratchet-v1@sha256:71dc4879cd4f5615ee540b8b24b3653e59b26a71decb982d15d7528c8ccdaf10
git -C "$tmp" init -q
git -C "$tmp" fetch -q --depth=1 "${1:-https://github.com/MuncleUscles/pnp.fun.git}" "$pin"
test "$(git -C "$tmp" rev-parse "$pin:ratchet")" = 9b59c25b7346abda5f55ba26f279c5a58105e25b
git -C "$tmp" checkout -q "$pin" -- ratchet
git -C "$tmp" apply --include='ratchet/*' "$base"/protocol-review/*.patch
mkdir "$tmp/input"
cp "$base"/audit/{paired,diagonals}.yul "$base"/audit/evidence/{paired,diagonals}.json \
   "$base/protocol-review/controls/mutants.py" "$tmp/input/"
chmod -R a+rX "$tmp/input" "$tmp/ratchet"
docker image inspect "$image" >/dev/null 2>&1 || docker pull --platform linux/amd64 "$image" >&2
timeout --kill-after=10s 600s docker run --rm --pull=never --platform linux/amd64 --network none \
  --read-only --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
  --cpus 2 --memory 5g --memory-swap 5g --pids-limit 128 \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,size=256m,mode=1777 \
  -e HOME=/tmp -e PYTHONHASHSEED=0 -e PYTHONPATH=/trusted \
  -v "$tmp/ratchet:/trusted/ratchet:ro" -v "$tmp/input:/input:ro" "$image" python3 -B -u /input/mutants.py
