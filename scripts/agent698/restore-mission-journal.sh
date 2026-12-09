#!/usr/bin/env bash
set -euo pipefail

directory="$RUNNER_TEMP/mission-state"
mkdir "$directory"
runs=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/mission-monitor.yml/runs?branch=main&status=completed&per_page=30" \
  --jq '.workflow_runs[] | select(.head_branch == "main" and (.event == "workflow_dispatch" or .event == "schedule")) | .id')
if [[ -z "$runs" ]]; then
  exit 0
fi

while IFS= read -r prior; do
  artifact=$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$prior/artifacts?name=mission-journal" \
    --jq '.artifacts[] | select(.name == "mission-journal" and .expired == false and .size_in_bytes > 0) | .id')
  if [[ -n "$artifact" ]]; then
    gh run download "$prior" --repo "$GITHUB_REPOSITORY" --name mission-journal --dir "$directory"
    test -s "$directory/journal.sqlite3"
    exit 0
  fi
done <<< "$runs"

echo 'No trusted mission journal is available from recent completed runs' >&2
exit 1
