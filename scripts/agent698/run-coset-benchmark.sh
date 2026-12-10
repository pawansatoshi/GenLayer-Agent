#!/usr/bin/env bash
set -euo pipefail

package="$RUNNER_TEMP/coset-input"
evidence="$RUNNER_TEMP/research-evidence"
image='ghcr.io/muncleuscles/open-math-ratchet-v1@sha256:71dc4879cd4f5615ee540b8b24b3653e59b26a71decb982d15d7528c8ccdaf10'
mkdir -m 755 "$package"
install -m 644 "$evidence/candidate.yul" "$package/candidate.yul"
if [[ -f "$evidence/frontier.json" ]]; then
  install -m 644 "$evidence/frontier.json" "$package/frontier.json"
fi
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-time 25 \
  'https://raw.githubusercontent.com/MuncleUscles/pq-ratchets/5356e45316584321031c8200816c1b1807dfbd34/research/artifacts/r-gf128-202612081527.json' \
  --output "$package/baseline.json"
chmod 644 "$package/baseline.json"
printf '%s  %s\n' 743ffbfb0589e4182625d4a95d8ec6323f52285b2fd8d414fd0d2a53244dc1a2 "$package/baseline.json" | sha256sum --check
timeout 120s docker pull "$image"
timeout 115s docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
  --user 65534:65534 --memory 2g --cpus 2 --pids-limit 64 --tmpfs /tmp:rw,nosuid,nodev,size=64m,mode=1777 \
  --env PYTHONPATH=/trusted \
  --volume "$GITHUB_WORKSPACE/.proof-tools/ratchet:/trusted/ratchet:ro" \
  --volume "$GITHUB_WORKSPACE/scripts/agent698/coset_benchmark.py:/benchmark.py:ro" \
  --volume "$package:/input:ro" \
  "$image" python3 -B /benchmark.py > "$RUNNER_TEMP/coset-corpus.partial"
jq -e '.scope == "pinned_official_corpus"' "$RUNNER_TEMP/coset-corpus.partial" >/dev/null
mv "$RUNNER_TEMP/coset-corpus.partial" "$evidence/corpus.json"
