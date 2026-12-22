#!/usr/bin/env bash
# Runs the checks for one tool: latest; forced only when latest was refused (ERESOLVE); alias always;
# ts6 (typescript@6 itself) only when all of these failed, to tell a bad fixture from an alias that does not help.
#   usage: probe/run_all_modes.sh <slug> <resultsdir>
set -u
slug=$1; res=$2
here=$(cd "$(dirname "$0")" && pwd)
bash "$here/run_tool.sh" "$slug" latest "$res/$slug/latest"
if jq -e '.install.eresolve or (.install.exit != 0)' "$res/$slug/latest/result.json" > /dev/null 2>&1; then
  bash "$here/run_tool.sh" "$slug" forced "$res/$slug/forced"
fi
bash "$here/run_tool.sh" "$slug" alias "$res/$slug/alias"
if ! cat "$res/$slug"/*/result.json | jq -es 'any(.[]; .pass)' > /dev/null 2>&1; then
  bash "$here/run_tool.sh" "$slug" ts6 "$res/$slug/ts6"
fi
exit 0
