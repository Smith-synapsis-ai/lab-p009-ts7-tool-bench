#!/usr/bin/env bash
# One check of one tool against one TypeScript.
#   usage: probe/run_tool.sh <slug> <mode> <outdir>
#   mode:  latest  typescript@latest (7.1.x), plain npm install
#          forced  typescript@latest with --legacy-peer-deps (only meaningful when latest was refused)
#          alias   typescript@npm:@typescript/typescript6 (Microsoft's TypeScript 6 compatibility package)
#          ts7_route  typescript@latest plus the optional tool.json field "ts7_route" ({"extra_deps": [...], "note": "..."}):
#                  the extra package upstream asks for on TypeScript 7; files in fixtures/<slug>/ts7_route/ replace the plain ones
#          ts6     typescript@6 itself (control: only when every other check failed)
#          next    typescript@latest plus the pre-release of the tool named in tool.json: "next_spec" (an exact version, so the
#                  result can be repeated) and "next_tag" (the npm dist-tag it came from). Never changes the verdict
# Copies fixtures/<slug>/ to a fresh temp dir, installs the tool + its extra deps + the TypeScript,
# runs fixtures/<slug>/tool.json "command", and writes <outdir>/result.json, install.log, run.log.
# Runs only on throwaway CI runners (no secrets). Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
set -u
slug=$1; mode=$2; out=$3
root=$(cd "$(dirname "$0")/.." && pwd)
fx="$root/fixtures/$slug"
[ -f "$fx/tool.json" ] || { echo "no fixture $fx/tool.json" >&2; exit 2; }
mkdir -p "$out"; out=$(cd "$out" && pwd)
work=$(mktemp -d)
cp -R "$fx"/. "$work"/
cd "$work"
[ -f package.json ] || echo '{"name":"fixture","private":true,"version":"0.0.0"}' > package.json

pkg=$(jq -r .package tool.json)
spec=$(jq -r '.spec // "latest"' tool.json)
cmd=$(jq -r .command tool.json)
timeout_s=$(jq -r '.timeout_s // 300' tool.json)
mapfile -t extra < <(jq -r '(.extra_deps // [])[]' tool.json)
flags=(--no-audit --no-fund)
[ "$(jq -r '.allow_scripts // false' tool.json)" = true ] || flags+=(--ignore-scripts)
case $mode in
  latest) ts="typescript@latest" ;;
  forced) ts="typescript@latest"; flags+=(--legacy-peer-deps) ;;
  alias)  ts="typescript@npm:@typescript/typescript6" ;;
  ts7_route)
    ts="typescript@latest"
    mapfile -t more < <(jq -r '(.ts7_route.extra_deps // [])[]' tool.json); extra+=("${more[@]}")
    [ -d ts7_route ] && cp -R ts7_route/. ./ ;;
  ts6)    ts="typescript@6" ;;
  next)
    ts="typescript@latest"
    spec=$(jq -r '.next_spec // empty' tool.json)
    [ -n "$spec" ] || { echo "$slug: no next_spec in tool.json" >&2; exit 2; } ;;
  *) echo "bad mode $mode" >&2; exit 2 ;;
esac
rm -rf ts7_route  # only that mode uses it, and it is copied by now

t0=$(date +%s)
npm install "${flags[@]}" "$pkg@$spec" "${extra[@]}" "$ts" > "$out/install.log" 2>&1
iexit=$?
if [ $iexit -ne 0 ] && ! grep -q "ERESOLVE" "$out/install.log"; then  # not a refusal: maybe the network, try once more
  sleep 10
  npm install "${flags[@]}" "$pkg@$spec" "${extra[@]}" "$ts" > "$out/install.log" 2>&1
  iexit=$?
fi
t1=$(date +%s)
# refused = npm stopped with ERESOLVE; "npm warn ERESOLVE overriding peer dependency" with exit 0 is only a warning
eresolve=false; [ $iexit -ne 0 ] && grep -q "ERESOLVE" "$out/install.log" && eresolve=true
legacy=false; [ "$mode" = forced ] && legacy=true
if { [ "$mode" = alias ] || [ "$mode" = ts6 ] || [ "$mode" = ts7_route ] || [ "$mode" = next ]; } && [ $eresolve = true ]; then  # the peer range excludes this TypeScript too (madge and 6): force it
  legacy=true
  npm install "${flags[@]}" --legacy-peer-deps "$pkg@$spec" "${extra[@]}" "$ts" >> "$out/install.log" 2>&1
  iexit=$?
fi
peer_warn=false; grep -qiE "npm (warn|WARN).*(peer|ERESOLVE overriding)|Could not resolve dependency" "$out/install.log" && peer_warn=true

tool_v=$(node -p "require('./node_modules/$pkg/package.json').version" 2>/dev/null || echo "")
ts_v=$(node -p "require('./node_modules/typescript/package.json').version" 2>/dev/null || echo "")
ts_name=$(node -p "require('./node_modules/typescript/package.json').name" 2>/dev/null || echo "")
peer=$(node -p "((require('./node_modules/$pkg/package.json').peerDependencies)||{}).typescript||''" 2>/dev/null || echo "")

rexit=null; rdur=null; missing="[]"; ran=false
if [ $iexit -eq 0 ]; then
  ran=true
  r0=$(date +%s)
  timeout "$timeout_s" bash -c "$cmd" > "$out/run.log" 2>&1
  rexit=$?
  rdur=$(( $(date +%s) - r0 ))
  missing=$(jq -c '[(.expect_files // [])[]]' tool.json | node -e '
    const fs=require("fs");const a=JSON.parse(fs.readFileSync(0,"utf8"));
    console.log(JSON.stringify(a.filter(f=>!fs.existsSync(f))))')
  er=$(jq -r '.expect_output // empty' tool.json)
  # optional "expect_in_files": {"path": "ERE", ...}: each file must exist and match
  while IFS=$'\t' read -r f re; do
    [ -n "$f" ] || continue
    { echo; echo "--- $f"; cat "$f"; } >> "$out/run.log" 2>&1
    grep -qE -- "$re" "$f" 2>/dev/null || missing=$(echo "$missing" | jq -c --arg r "$f:/$re/" '. + [$r]')
  done < <(jq -r '(.expect_in_files // {}) | to_entries[] | .key + "\t" + .value' tool.json)
  if [ -n "$er" ] && ! grep -qE "$er" "$out/run.log"; then missing=$(echo "$missing" | jq -c --arg r "$er" '. + ["output:/" + $r + "/"]'); fi
  # optional "expect_failure": {"command": "...", "output": "ERE"}: a second command, run only when the
  # first one succeeded, on a file with a deliberate mistake. It must exit non-zero and report the mistake;
  # a checker that silently checks nothing fails here.
  neg=$(jq -r '.expect_failure.command // empty' tool.json)
  if [ -n "$neg" ] && [ $rexit -eq 0 ] && [ "$missing" = "[]" ]; then
    nre=$(jq -r '.expect_failure.output' tool.json)
    timeout "$timeout_s" bash -c "$neg" > "$out/neg.log" 2>&1
    nexit=$?
    { echo; echo "--- second step, a deliberate mistake that must be reported: $neg"; cat "$out/neg.log"; echo "--- exit $nexit"; } >> "$out/run.log"
    if [ $nexit -eq 0 ] || ! grep -qE -- "$nre" "$out/neg.log"; then missing=$(echo "$missing" | jq -c --arg r "deliberate-error:/$nre/" '. + [$r]'); fi
    rm -f "$out/neg.log"
  fi
else
  : > "$out/run.log"
fi

# Which TypeScript does the tool itself load? (root copy, its own nested copy, or one bundled in its files)
own_ts='{}'; [ $iexit -eq 0 ] && own_ts=$(node "$root/probe/own_typescript.js" "$pkg" 2>/dev/null || echo '{}')
[ -n "$own_ts" ] || own_ts='{}'

pass=false
if [ "$ran" = true ] && [ "$rexit" = 0 ] && [ "$missing" = "[]" ]; then pass=true; fi

jq -n --arg slug "$slug" --arg mode "$mode" --arg pkg "$pkg" --arg tool_v "$tool_v" \
  --arg ts_v "$ts_v" --arg ts_name "$ts_name" --arg peer "$peer" --arg cmd "$cmd" \
  --arg node "$(node -v)" --arg npm "$(npm -v)" --arg at "$(date -u +%FT%TZ)" \
  --argjson iexit $iexit --argjson idur $((t1 - t0)) --argjson eresolve $eresolve --argjson peer_warn $peer_warn \
  --argjson ran $ran --argjson rexit "$rexit" --argjson rdur "$rdur" --argjson missing "$missing" --argjson pass $pass --argjson own_ts "$own_ts" --argjson legacy $legacy \
  --arg itail "$(tail -n 40 "$out/install.log")" --arg rtail "$(tail -n 60 "$out/run.log")" '
  {slug:$slug, mode:$mode, at:$at, package:$pkg, tool_version:$tool_v, peer_typescript:$peer,
   typescript:{name:$ts_name, version:$ts_v}, tool_typescript:$own_ts, node:$node, npm:$npm, command:$cmd,
   install:{exit:$iexit, seconds:$idur, eresolve:$eresolve, peer_warning:$peer_warn, legacy_peer_deps:$legacy, log_tail:$itail},
   run:{ran:$ran, exit:$rexit, seconds:$rdur, missing:$missing, log_tail:$rtail},
   pass:$pass}' > "$out/result.json"
rm -rf "$work"
echo "$slug $mode install=$iexit eresolve=$eresolve run=$rexit pass=$pass ts=$ts_name@$ts_v tool=$tool_v"
