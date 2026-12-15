#!/usr/bin/env bash
# Run from the repository root. Only public, pinned inputs enter the sandbox.
set -euo pipefail
pin=4990e5ece1aba32062c71b1264b27c75ac70ccbf
image=ghcr.io/muncleuscles/open-math-ratchet-v1@sha256:71dc4879cd4f5615ee540b8b24b3653e59b26a71decb982d15d7528c8ccdaf10
root="$PWD/research/ethpq"
review="$root/protocol-review"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp"/{trusted,inputs,audit}
git init --quiet --bare "$tmp/cache"
git -C "$tmp/cache" fetch -q --depth=1 https://github.com/MuncleUscles/pnp.fun.git "$pin"
test "$(git -C "$tmp/cache" rev-parse FETCH_HEAD)" = "$pin"
test "$(git -C "$tmp/cache" rev-parse "$pin:ratchet")" = 9b59c25b7346abda5f55ba26f279c5a58105e25b
git -C "$tmp/cache" archive "$pin" ratchet | tar -xf - -C "$tmp/trusted"
cp "$review"/falcon-boundary-corpus/{tests-only.patch,replay.py} "$tmp/inputs/"
cp "$review/independent/review.py" "$root/falcon_arithmetic_review.py" "$tmp/inputs/"
cp "$root"/audit/{paired.yul,diagonals.yul,kernel.py,vectors.py} "$tmp/audit/"
(
  cd "$tmp/trusted"
  printf '%s  %s\n' fb21380c8f0d5015e6a417cb925186e73bbfcd6578e74e066a3ab7a74818492c ../inputs/tests-only.patch | sha256sum -c - >&2
  git apply --check ../inputs/tests-only.patch
  git apply ../inputs/tests-only.patch
  test "$(git hash-object tests/test_falcon_boundary_corpus.py)" = 9d8b52810ed62a1f8e95a0a8f66d2980b6038675
)
chmod -R a+rX "$tmp"/{trusted,inputs,audit}
docker pull --platform linux/amd64 "$image" >&2
run() {
  timeout --kill-after=10s 300s docker run --rm --pull=never --platform linux/amd64 \
    --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --user 65534:65534 --cpus 2 --memory 4g --memory-swap 4g --pids-limit 128 \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=256m,mode=1777 \
    -e HOME=/tmp -e PYTHONPATH=/trusted:/trusted/tests:/research -e PYTHONHASHSEED=0 \
    -v "$tmp/trusted:/trusted:ro" -v "$tmp/inputs:/review:ro" -v "$tmp/audit:/research:ro" \
    "$image" python3 -B -u "/review/$1"
}
run replay.py >&2
run falcon_arithmetic_review.py >&2
run review.py
