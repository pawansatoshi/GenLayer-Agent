#!/usr/bin/env bash
set -euo pipefail

repository="$GITHUB_REPOSITORY"
directory="$RUNNER_TEMP/mission-state"
workflow="repos/$repository/actions/workflows/mission-monitor.yml"
mkdir "$directory"
workflow_id=$(gh api "$workflow" --jq '.id')

# Index artifacts directly so runs that could not upload one do not bury state.
page=1
while :; do
  index=$(gh api "repos/$repository/actions/artifacts?name=mission-journal&per_page=100&page=$page")
  candidates=$(jq -r '.artifacts[] | select(.name == "mission-journal" and .expired == false
    and .size_in_bytes > 0 and .workflow_run.head_branch == "main") | .workflow_run.id' <<< "$index")
  while IFS= read -r prior; do
    [[ "$prior" =~ ^[0-9]+$ ]] || continue
    trusted=$(gh api "repos/$repository/actions/runs/$prior" | jq -r --argjson id "$workflow_id" --arg repo "$repository" '
      select(.workflow_id == $id and .status == "completed" and .head_branch == "main" and
        .head_repository.full_name == $repo and (.event == "workflow_dispatch" or .event == "schedule")) | .id')
    if [[ "$trusted" == "$prior" ]]; then
      gh run download "$prior" --repo "$repository" --name mission-journal --dir "$directory"
      test -s "$directory/journal.sqlite3"
      exit 0
    fi
  done <<< "$candidates"
  total=$(jq -er '.total_count | numbers' <<< "$index")
  if (( page * 100 >= total )); then
    break
  fi
  ((page += 1))
done

completed=$(gh api "$workflow/runs?branch=main&status=completed&per_page=1" --jq '.total_count')
if [[ "$completed" == 0 ]]; then
  exit 0
fi
echo 'No trusted mission journal is available among retained artifacts' >&2
exit 1
