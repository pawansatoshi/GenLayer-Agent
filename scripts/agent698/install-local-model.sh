#!/usr/bin/env bash
set -euo pipefail

cache="$RUNNER_TEMP/agent698-model-cache"
runtime="$RUNNER_TEMP/agent698-model"
mkdir -p "$cache" "$runtime"

verified_download() {
  local url="$1" destination="$2" sha="$3" limit="$4"
  if [[ -f "$destination" ]] && printf '%s  %s\n' "$sha" "$destination" | sha256sum --check --status; then
    return
  fi
  rm -f -- "$destination" "$destination.partial"
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --connect-timeout 12 --max-time "$limit" "$url" --output "$destination.partial"
  printf '%s  %s\n' "$sha" "$destination.partial" | sha256sum --check --status
  mv -- "$destination.partial" "$destination"
}

verified_download 'https://github.com/ggml-org/llama.cpp/releases/download/b13098/llama-b13098-bin-ubuntu-x64.tar.gz' \
  "$cache/llama.tar.gz" '6e9891c4d3af850a1f879aae301e2cc0c45f30d5da2efae9551788cfe2e627e8' 55
verified_download 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf?download=true' \
  "$cache/model.gguf" '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db' 130

tar --extract --gzip --file "$cache/llama.tar.gz" --directory "$runtime" --no-same-owner --no-same-permissions
ln -- "$cache/model.gguf" "$runtime/model.gguf"
