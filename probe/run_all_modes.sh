#!/usr/bin/env bash
# Runs the checks for one tool: latest; forced only when latest was refused (ERESOLVE); alias always;
# ts7_route only when tool.json names an extra package for TypeScript 7;
# ts6 (typescript@6 itself) only when all of these failed, to tell a bad fixture from an alias that does not help;
# next (a pre-release of the tool, tool.json "next_spec") only when latest did not pass.
#   usage: probe/run_all_modes.sh <slug> <resultsdir>
set -u
slug=$1; res=$2
here=$(cd "$(dirname "$0")" && pwd)
bash "$here/run_tool.sh" "$slug" latest "$res/$slug/latest"
if jq -e '.install.eresolve or (.install.exit != 0)' "$res/$slug/latest/result.json" > /dev/null 2>&1; then
  bash "$here/run_tool.sh" "$slug" forced "$res/$slug/forced"
fi
bash "$here/run_tool.sh" "$slug" alias "$res/$slug/alias"
# (not when the plain fixture already installs that package, as for typia: it would repeat `latest`)
fx="$here/../fixtures/$slug"
if jq -e '((.ts7_route.extra_deps // []) - (.extra_deps // [])) | length > 0' "$fx/tool.json" > /dev/null || [ -d "$fx/ts7_route" ]; then
  bash "$here/run_tool.sh" "$slug" ts7_route "$res/$slug/ts7_route"
fi
if ! cat "$res/$slug"/*/result.json | jq -es 'any(.[]; .pass)' > /dev/null 2>&1; then
  bash "$here/run_tool.sh" "$slug" ts6 "$res/$slug/ts6"
fi
# last, so that a pre-release that passes does not hide the ts6 control
if jq -e '(.next_spec // "") != ""' "$fx/tool.json" > /dev/null && ! jq -e '.pass' "$res/$slug/latest/result.json" > /dev/null 2>&1; then
  bash "$here/run_tool.sh" "$slug" next "$res/$slug/next"
fi
exit 0
