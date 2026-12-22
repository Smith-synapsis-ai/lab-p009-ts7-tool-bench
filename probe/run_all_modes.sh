#!/usr/bin/env bash
# Runs the checks for one tool: latest; forced only when latest was refused (ERESOLVE); alias always.
#   usage: probe/run_all_modes.sh <slug> <resultsdir>
set -u
slug=$1; res=$2
here=$(cd "$(dirname "$0")" && pwd)
bash "$here/run_tool.sh" "$slug" latest "$res/$slug/latest"
if jq -e '.install.eresolve or (.install.exit != 0)' "$res/$slug/latest/result.json" > /dev/null 2>&1; then
  bash "$here/run_tool.sh" "$slug" forced "$res/$slug/forced"
fi
bash "$here/run_tool.sh" "$slug" alias "$res/$slug/alias"
exit 0
