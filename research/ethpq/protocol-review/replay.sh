#!/usr/bin/env bash
# Research checkout only. Invoke from repository root. No writes to upstream.
set -euo pipefail
dir="$PWD/research/ethpq/protocol-review"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
pin=3e136388c6775347cad173285e263603fd65aea3
main=f454d824e32cdc8dd58e6f7ca3c097d89627bcd4
image=ghcr.io/muncleuscles/open-math-ratchet-v1@sha256:71dc4879cd4f5615ee540b8b24b3653e59b26a71decb982d15d7528c8ccdaf10
case "${1:-}" in
    gf|paired) patch=gf128 ;;
    fal|diagonals) patch=falcon_sparse ;;
    tests) pin=$main ;;
    *) echo "expected tests, paired, gf, diagonals or fal" >&2; exit 2 ;;
esac
mkdir "$tmp/input"
git init -q "$tmp/protocol"
repo=(git -C "$tmp/protocol")
"${repo[@]}" fetch --quiet --depth=1 https://github.com/MuncleUscles/pnp.fun.git "$pin"
test "$("${repo[@]}" rev-parse "$pin:ratchet")" = 9b59c25b7346abda5f55ba26f279c5a58105e25b
"${repo[@]}" checkout -q "$pin" -- ratchet tests
if [[ $1 == tests ]]; then
    "${repo[@]}" apply --check "$dir/falcon_sparse.patch" "$dir/gf128.patch"
    "${repo[@]}" apply "$dir/gf128.patch" "$dir/falcon_sparse.patch"
    docker pull --platform linux/amd64 "$image" >&2
else
    cp "$dir/$patch.patch" "$tmp/input/proposal.patch"
    "${repo[@]}" apply --check "$tmp/input/proposal.patch"
    "${repo[@]}" apply "$tmp/input/proposal.patch"
    cp "$dir/check.py" "$tmp/input/"
    cp "$dir/../audit/evidence/$1.json" "$tmp/input/baseline.json"
    bash research/ethpq/audit/reproduce.sh "$1" --export > "$tmp/input/artifact.json"
fi
chmod -R a+rX "$tmp"/{input,protocol/ratchet,protocol/tests}
isolated_python() {
    timeout --kill-after=10s 650s docker run --rm --pull=never --platform linux/amd64 --network none \
      --read-only --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
      --cpus 2 --memory 5g --memory-swap 5g --pids-limit 128 \
      --tmpfs /tmp:rw,noexec,nosuid,nodev,size=256m,mode=1777 \
      -e HOME=/tmp -e PYTHONHASHSEED=0 -e PYTHONPATH=/trusted \
      -v "$tmp/protocol/ratchet:/trusted/ratchet:ro" -v "$tmp/protocol/tests:/trusted/tests:ro" \
      -v "$tmp/input:/input:ro" "$image" python3 -B -u "$@"
}
if [[ $1 == tests ]]; then
    isolated_python -m unittest discover -s /trusted/tests -p 'test_partition_*.py' -v
    isolated_python -m unittest discover -s /trusted/tests -p test_unpackz_partition.py -v
    isolated_python /trusted/tests/test_ratchet_conditional_square.py
else
    isolated_python -I /input/check.py "$1"
fi
