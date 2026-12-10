#!/usr/bin/env bash
set -euo pipefail

repository="$GITHUB_REPOSITORY"
case "${1:-mission}" in
  mission) filename=mission-monitor.yml; artifact=mission-journal; directory="$RUNNER_TEMP/mission-state"; journal=journal.sqlite3; prior_status=completed ;;
  research) filename=intelligence.yml; artifact=research-checkpoint; directory="$RUNNER_TEMP/research-state"; journal=research.sqlite3; prior_status=success ;;
  *) exit 2 ;;
esac
workflow="repos/$repository/actions/workflows/$filename"
mkdir "$directory"
workflow_id=$(gh api "$workflow" --jq '.id')

# GitHub's filtered artifact response has returned checkpoints out of time order.
index_file="$directory/checkpoints.tsv"
: > "$index_file"
page=1
while :; do
  index=$(gh api "repos/$repository/actions/artifacts?name=$artifact&per_page=100&page=$page")
  jq -r --arg artifact "$artifact" '.artifacts[] | select(.name == $artifact and .expired == false
    and .size_in_bytes > 0 and .workflow_run.head_branch == "main" and (.created_at | type) == "string")
    | [.created_at,.workflow_run.id] | @tsv' <<< "$index" >> "$index_file"
  total=$(jq -er '.total_count | numbers' <<< "$index")
  if (( page * 100 >= total )); then
    break
  fi
  ((page += 1))
done

restored=false
while IFS=$'\t' read -r created prior; do
  [[ "$created" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ && "$prior" =~ ^[0-9]+$ ]] || continue
  trusted=$(gh api "repos/$repository/actions/runs/$prior" | jq -r --argjson id "$workflow_id" --arg repo "$repository" --arg workflow "$filename" '
    select(.workflow_id == $id and .status == "completed" and .head_branch == "main" and
      .head_repository.full_name == $repo and (.event == "workflow_dispatch" or .event == "schedule"
      or ($workflow == "intelligence.yml" and .event == "push"))) | .id')
  if [[ "$trusted" != "$prior" ]]; then
    continue
  fi
  destination="$directory"
  if [[ "$restored" == true ]]; then
    destination="$directory/previous"
  fi
  gh run download "$prior" --repo "$repository" --name "$artifact" --dir "$destination"
  test -s "$destination/$journal"
  echo "Restored trusted checkpoint from GitHub run $prior"
  if [[ "$restored" == true || "$filename" == mission-monitor.yml ]]; then
    exit 0
  fi
  restored=true
done < <(LC_ALL=C sort -t $'\t' -k1,1r -k2,2nr "$index_file" | awk '!seen[$2]++')

if [[ "$restored" == true ]]; then
  exit 0
fi
completed=$(gh api "$workflow/runs?branch=main&status=$prior_status&per_page=1" --jq '.total_count')
if [[ "$completed" == 0 ]]; then
  exit 0
fi
echo 'No trusted checkpoint is available among retained artifacts' >&2
exit 1
