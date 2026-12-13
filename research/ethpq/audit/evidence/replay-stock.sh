#!/usr/bin/env bash
# Local diagnostics only. Run from repository root for a new experiment.
set -euo pipefail
case "${1:-}" in
  paired) seconds=480 ;;
  diagonals) seconds=420 ;;
  control) seconds=360 ;;
  *) echo "expected paired, diagonals or control" >&2; exit 2 ;;
esac
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
bash research/ethpq/audit/reproduce.sh "$1" --export > "$tmp/artifact.json"
pin=3e136388c6775347cad173285e263603fd65aea3
image=ghcr.io/muncleuscles/open-math-ratchet-v1@sha256:71dc4879cd4f5615ee540b8b24b3653e59b26a71decb982d15d7528c8ccdaf10
git -C "$tmp" init -q
git -C "$tmp" fetch -q --depth=1 https://github.com/MuncleUscles/pnp.fun.git "$pin"
git -C "$tmp" checkout -q "$pin" -- ratchet
chmod -R a+rX "$tmp/ratchet" "$tmp/artifact.json"
docker run --rm --platform linux/amd64 --pull=never --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --user 65534:65534 --memory 3800m --memory-swap 3800m \
  --cpus 1 --pids-limit 128 --tmpfs /tmp:rw,noexec,nosuid,nodev,size=256m,mode=1777 \
  -e HOME=/tmp -e PYTHONHASHSEED=0 -v "$tmp/ratchet:/trusted/ratchet:ro" \
  -v "$tmp/artifact.json:/input/artifact.json:ro" "$image" timeout -k 5 "$seconds" \
  python3 -I -B /trusted/ratchet/run.py evm-equivalence-v1 /input/artifact.json
