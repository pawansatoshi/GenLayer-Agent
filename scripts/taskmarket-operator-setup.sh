#!/usr/bin/env bash
# Operator-run setup on a persistent, trusted machine. No paid actions.
set -euo pipefail
umask 077
EXPECTED='0x804d703372A070525A8a8c633E98A87e2B52e3B4'
VERSION='1.57.1'
INTEGRITY='sha512-UgyYVq3PYd0+TBtbNJK4pok2vLrr1HboekM3r2Vd5JR5255AlR45U3WcbMwCozNebboIQhI8OV+jcaA9C97FRA=='
if [[ ! -t 0 || ! -t 1 ]]; then
  echo 'Use an interactive trusted terminal; no unattended legal acceptance.' >&2
  exit 1
fi
if ! command -v npm >/dev/null || ! command -v node >/dev/null; then
  echo 'Install Node.js 22 or newer and npm first.' >&2
  exit 1
fi
actual="$(npm view "@lucid-agents/taskmarket@$VERSION" dist.integrity)"
[[ "$actual" == "$INTEGRITY" ]] || { echo 'Package integrity metadata mismatch; stopped.' >&2; exit 1; }
npm install --global --ignore-scripts "@lucid-agents/taskmarket@$VERSION"
[[ "$(taskmarket --version)" == "$VERSION" ]] || { echo 'CLI version mismatch; stopped.' >&2; exit 1; }
# Do not consume an inherited import key. The owner provides it through the
# first-party CLI's hidden interactive prompt, not a shell argument or chat.
unset TASKMARKET_IMPORT_KEY
if [[ ! -f "$HOME/.taskmarket/keystore.json" ]]; then
  echo "Import only the existing dedicated Agent 698 wallet: $EXPECTED"
  taskmarket --network tempo wallet import
fi
chmod 600 "$HOME/.taskmarket/keystore.json"
# Check only public CLI output; never read or print the keystore.
address_output="$(taskmarket --network tempo address)"
EXPECTED_ADDRESS="$EXPECTED" ADDRESS_OUTPUT="$address_output" node -e '
const s=process.env.ADDRESS_OUTPUT.trim();
let address=s;
try {const x=JSON.parse(s);address=x.data?.address ?? x.address ?? "";}catch{}
if(typeof address!=="string" || address.toLowerCase()!==process.env.EXPECTED_ADDRESS.toLowerCase()){
  console.error("Existing Taskmarket address does not match Agent 698. Stop; do not overwrite it.");process.exit(1);
}
console.log("Linked wallet verified: "+address);
'
taskmarket --network tempo legal status
echo 'If enforcement is enabled and acceptance is missing, review the current four canonical policies.'
echo 'Only the operator may choose to accept. To do so interactively, run:'
echo '  taskmarket --network tempo legal accept'
echo 'Then verify with: taskmarket --network tempo legal status'
taskmarket --network tempo wallet balance --address "$EXPECTED"
echo 'No paid task was created by this script.'
