#!/usr/bin/env python3
"""Turns the raw probe results into data/matrix.json, history.csv, changes.json, errors.json and raw/latest/,
and rewrites the matrix block in README.md.

  usage: collect.py <resultsdir> [--data data] [--fixtures fixtures] [--readme README.md] [--run-url URL] [--now ISO]

<resultsdir> is what `gh run download` gives: r-<slug>/<slug>/<mode>/result.json (+ install.log, run.log).
A plain <slug>/<mode>/result.json layout works too. Python standard library only.
Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).

Verdict rules, in this order (see README):
  1. latest fails and nothing else passed (alias, typescript@6 itself, ...)       -> unclear
     (when latest passes, the alias result does not matter: some tools now need TypeScript 7)
  2. latest passes, but the tool loaded its own TypeScript older than 7           -> own-typescript
  3. latest installs and passes                                                   -> works
  4. latest installs and fails                                                    -> crashes
  5. latest refused by npm, forced install passes                                 -> works-forced
  6. latest refused by npm, forced fails too                                      -> refuses-install
The `next` check (a pre-release of the tool) never counts here: the verdict is about the normal release.
"""
import argparse
import csv
import datetime
import json
import os
import re
import shutil
import sys
from pathlib import Path

import readme

VERDICTS = ["works", "works-forced", "refuses-install", "crashes", "own-typescript", "unclear"]
STABLE = ["latest", "forced", "alias", "ts7_route", "ts6"]  # checks of the normal release: only these decide the verdict
MODES = STABLE + ["next"]
CATEGORIES = ["linter", "test", "runner", "bundler", "dts", "framework", "docs", "codegen", "analysis", "transform", "types", "other"]
HISTORY_FIELDS = ["date", "slug", "tool_version", "typescript", "verdict", "alias", "error_slug"]
ALIAS_CMD = "npm i -D typescript@npm:@typescript/typescript6"
MARKER = "--- second step"

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
TMP = re.compile(r"(?:file://)?(?:/private)?/(?:var/folders/\S+?/T|tmp)/tmp\.[A-Za-z0-9]+")
NETWORK = re.compile(r"\b(ECONNRESET|ECONNREFUSED|ETIMEDOUT|ENOTFOUND|EAI_AGAIN|ERR_SOCKET_TIMEOUT|E50[0-9]|E429)\b")


# ---------- text ----------

def clean(text):
    """Remove ANSI codes, carriage returns and the temp folder of the run."""
    text = ANSI.sub("", text or "").replace("\r", "")
    return TMP.sub(".", text)


def tidy_line(line):
    line = re.sub(r"\s*\(?\b\d+(?:\.\d+)?\s?m?s\)?\s*$", "", line.strip()) if re.search(r"\(\d[\d.]*\s?m?s\)\s*$", line) else line.strip()
    line = re.sub(r"^\d{1,2}:\d{2}:\d{2}(\s?[AP]M)?\s+(\(\d+\)\s+)?", "", line)  # clock, and the process id that Stryker adds
    line = re.sub(r"\s+", " ", line)
    return line if len(line) <= 300 else line[:297].rstrip() + "..."


NOISE = re.compile(
    r"^(at\s|npm (error|ERR!|warn|WARN|notice)|Node\.js v|Oops! |ESLint: \d|\^+$|~+$|\d+\s*\||[|>]\s*\d+\s*\||---|"
    r"requireStack|Require stack|- /|\}|\{|code: |A complete log|Test Suites:|Tests:|Snapshots:|Time:)")
# strongest first; within one group the first line in the log wins
STRONG = [
    re.compile(r"(?i:does not (expose|support|currently support)|is not supported|requires (the )?TypeScript|unsupported TypeScript)|"
               r"\b[A-Z]\w*(Error|Exception)\b(\s*\[\w+\])?:\s*\S|(^|\s)Error(\s*\[\w+\])?:\s*\S|\berror TS\d+:|"
               r"Cannot find (module|package)|\bERR_[A-Z_]+\b|"
               r"is not a function|is not a constructor|Cannot read propert|is not defined by \"exports\""),
    re.compile(r"\berror\b[\s:\]]|\bfailed\b|\bfatal\b|✘|\[!\]", re.I),
]
# "Error: Module build failed (from ./x/ts-loader.js):" only introduces the error on a later line
WRAPPER = re.compile(r":$|\bModule (build failed|parse failed|error|warning)\s*(\(from [^)]*\))?$", re.I)


def drop_lead_in(line, following):
    """"It failed. Either" + a list on the next lines -> "It failed.": the start of a sentence that goes on in a list says nothing alone."""
    if not re.match(r"\s*[-*•]\s", following) or re.search(r"[.!?:;)\]}'\"`]$", line):
        return line
    whole = re.match(r"(.*[.!?])\s+\S.*$", line)
    return whole[1] if whole else line


def pick_error(log):
    """The first line that names the real failure, or None. A line that only introduces the failure is the last choice of its group."""
    raw = clean(log).splitlines()
    lines = [drop_lead_in(tidy_line(x), after) for x, after in zip(raw, raw[1:] + [""])]
    lines = [x for x in lines if x and not NOISE.match(x)]
    for group in STRONG:
        found = [x for x in lines if group.search(x)]
        if found:
            return next((x for x in found if not WRAPPER.search(x)), found[0])
    return None


def install_summary(log):
    """`ERESOLVE ...: peer typescript@"<7" from x@1` from an npm install log, or the first npm error."""
    lines = [re.sub(r"^npm (error|ERR!)\s*", "", tidy_line(x)) for x in clean(log).splitlines()
             if re.match(r"\s*npm (error|ERR!)", x)]
    head = next((x for x in lines if x.startswith("ERESOLVE")), None)
    dep = None
    for i, x in enumerate(lines):
        if x.startswith("Could not resolve dependency"):
            dep = next((y for y in lines[i + 1:] if y), None)
            break
    if head:
        return tidy_line(f"npm error {head}: {dep}" if dep else f"npm error {head}")
    return next((f"npm error {x}" for x in lines if x and not x.startswith("code ")), None)


def error_slug(slug, error, taken=()):
    if not error:
        return None
    s = re.sub(r"(\./|\.\./|/|[A-Za-z]:\\)?[\w@.\-]+(/[\w@.\-]+)+(:\d+)*", " ", error) if len(error) > 60 else error
    s = re.sub(r"^(\s*\[[^\]]*\])*\W*", "", s)
    s = re.sub(r"^(\(!\)\s*)?((Uncaught\s+)?\w*Error(\s*\[\w+\])?|error|npm error)\s*:?\s+", "", s)
    s = re.sub(r"\(?\bversion \d+(\.\d+)+\)?|\bv?\d+\.\d+\.\d+\S*", " ", s)
    s = re.sub(r"['’]", "", s)
    words, own = re.findall(r"[a-z0-9]+", s.lower()), re.findall(r"[a-z0-9]+", slug)
    if words[:len(own)] == own:  # "typescript-eslint does not ...": do not repeat the tool name
        words = words[len(own):]
    words = words[:8]
    base = "-".join([slug] + words)[:100].strip("-")
    out, n = base, 2
    while out in taken:
        out, n = f"{base}-{n}", n + 1
    return out


# ---------- verdict ----------

def major(version):
    m = re.match(r"(\d+)", version or "")
    return int(m.group(1)) if m else None


def refused(check):
    # an ERESOLVE *warning* with exit code 0 is not a refusal: npm installed the tool
    return check["install"].get("exit") != 0


def own_typescript(check):
    """The tool's own TypeScript older than 7 (nested package or bundled file), or None."""
    t = check.get("tool_typescript") or {}
    r = t.get("resolved") or {}
    if r.get("path") and r["path"] != "typescript" and (major(r.get("version")) or 99) < 7:
        return {"version": r["version"], "how": "nested", "path": r["path"]}
    for n in t.get("nested") or []:
        if (major(n.get("version")) or 99) < 7:
            return {"version": n["version"], "how": "nested", "path": n["path"]}
    for b in t.get("bundled") or []:
        if (major(b.get("version")) or 99) < 7:
            return {"version": b["version"], "how": "bundled", "path": b["file"]}
    return None


def decide(checks, uses_ts_api=True):
    """checks: {mode: result.json}. Returns the verdict."""
    latest, forced = checks.get("latest"), checks.get("forced")
    if not latest or not any(c.get("pass") for m, c in checks.items() if m != "next"):  # no proof that the fixture itself is valid
        return "unclear"
    if not refused(latest):
        if not latest["pass"]:
            return "crashes"
        return "own-typescript" if uses_ts_api is not False and own_typescript(latest) else "works"
    if not forced:
        return "unclear"
    return "works-forced" if forced["pass"] else "refuses-install"


def network_failure(check):
    log = check.get("_install") or check["install"].get("log_tail", "")
    return check["install"].get("exit") not in (0, None) and not check["install"].get("eresolve") and bool(NETWORK.search(log))


def run_log(check):
    return check.get("_run") or (check.get("run") or {}).get("log_tail", "")


def run_error(check):
    """The error line of a failed check, or None when the tool printed none."""
    if refused(check):
        return install_summary(check.get("_install") or check["install"].get("log_tail", ""))
    log = run_log(check)
    if any(str(m).startswith("deliberate-error:") for m in (check["run"].get("missing") or [])) and MARKER in log:
        log = log.split(MARKER, 1)[1].split("\n", 1)[-1]
    return pick_error(log)


def ts_label(v):
    return ".".join((v or "7.1").split(".")[:2])


def verdict_text(verdict, name, ts, checks, own):
    v = ts_label(ts)
    if verdict == "crashes":
        latest = checks["latest"]
        miss = (latest["run"] or {}).get("missing") or []
        lead = f"npm installs it next to TypeScript {v} " + ("with only a warning" if latest["install"].get("peer_warning") else "without an error")
        if any(str(m).startswith("deliberate-error:") for m in miss):
            return f"{lead}, but it did not report a deliberate mistake in our fixture."
        return f"{lead}, then it fails our fixture."
    return {
        "works": f"It passed our fixture with TypeScript {v}.",
        "works-forced": f"npm refuses to install it next to TypeScript {v}, but it passed our fixture when the install was forced.",
        "refuses-install": f"npm refuses to install it next to TypeScript {v}, and it fails our fixture when the install is forced.",
        "own-typescript": f"It passed our fixture in a TypeScript {v} project, but it uses its own copy of TypeScript {own['version'] if own else '6'}, not yours.",
        "unclear": f"No result: our fixture did not pass with TypeScript 6 either, so it says nothing about TypeScript {v}.",
    }[verdict]


def fix_text(verdict, pkg, fix, ts, alias_forced=False, ts6=None, route=None, alias_failed=False):
    v = ts_label(ts)
    cmd = ALIAS_CMD + (" --legacy-peer-deps" if alias_forced else "")
    alias = f"Passed our fixture with the TypeScript 6 alias: {cmd}"
    if alias_forced:
        alias += " (npm refuses the alias without that flag)"
    if verdict == "unclear":
        return None
    if verdict in ("works", "own-typescript"):
        t = f"No fix needed: it passed our fixture with TypeScript {v}."
        if alias_failed:
            t += " It did not pass with the TypeScript 6 alias, so do not add the alias for this tool."
        return t
    if verdict == "works-forced":
        t = f"Passed our fixture with a forced install: npm i -D {pkg} typescript@latest --legacy-peer-deps"
        return t + (f" It also passed with the TypeScript 6 alias: {cmd}" if fix["alias"] == "pass" else "")
    if fix.get("ts7_route") == "pass" and route:
        config = route.get("config") or {}
        entry = f", and in {config['file']}: {config['line']}" if config else ""
        keep = f" With TypeScript {v} kept, it passed after adding: npm i -D {' '.join(route['extra_deps'])}{entry}. {route.get('note', '')}".rstrip()
        return (alias + "." + keep) if fix["alias"] == "pass" else keep.strip()
    if fix.get("ts7_route") == "fail" and route and fix["alias"] == "pass":
        return f"{alias}. Keeping TypeScript {v} and adding {' '.join(route['extra_deps'])} did not make our fixture pass."
    if fix["alias"] == "pass":
        return alias
    if ts6 and ts6.get("pass"):
        flag = " --legacy-peer-deps" if ts6["install"].get("legacy_peer_deps") else ""
        return f"The TypeScript 6 alias did not help. It passed our fixture with TypeScript 6 itself: npm i -D typescript@6{flag}"
    return "No fix we tested worked."


def next_text(info, ts, passed):
    """One sentence about the pre-release check. info: the `next` field of a tool."""
    tag = f" (npm tag {info['tag']})" if info.get("tag") else ""
    return f"The pre-release {info['version']}{tag} {'passed' if passed else 'did not pass'} our fixture on TypeScript {ts_label(ts)}"


# ---------- reading and writing ----------

def load_results(root):
    """{slug: {mode: result}} from r-<slug>/<slug>/<mode>/result.json or <slug>/<mode>/result.json."""
    out = {}
    for f in sorted(Path(root).rglob("result.json")):
        mode, slug = f.parent.name, f.parent.parent.name
        if mode not in MODES:
            continue
        try:
            r = json.loads(f.read_text())
        except ValueError:
            print(f"warning: unreadable {f}", file=sys.stderr)
            continue
        for key, name in (("_install", "install.log"), ("_run", "run.log")):
            p = f.parent / name
            r[key] = p.read_text(errors="replace") if p.exists() else ""
        r["_file"] = str(f)
        out.setdefault(slug, {})[mode] = r
    return out


def tail(check):
    text = clean(run_log(check) if not refused(check) else (check.get("_install") or check["install"].get("log_tail", "")))
    return "\n".join(text.strip().splitlines()[-60:])[-6000:]


def build_entry(slug, checks, meta, prev, today, taken):
    latest = checks.get("latest")
    any_check = next(checks[m] for m in ("alias", "forced", "latest") if m in checks)
    first = lambda key: next((checks[m][key] for m in STABLE if m in checks and checks[m].get(key)), "")
    uses = meta.get("uses_ts_api", "unknown")
    verdict = decide(checks, uses)
    ts = ((latest or any_check).get("typescript") or {}).get("version") or \
        ((checks.get("forced") or {}).get("typescript") or {}).get("version")
    own = own_typescript(latest) if verdict == "own-typescript" else None
    failing = {"crashes": "latest", "refuses-install": "forced"}.get(verdict)
    error = run_error(checks[failing]) if failing else None
    inst = install_summary(latest.get("_install") or latest["install"].get("log_tail", "")) if latest and refused(latest) else None
    if verdict == "refuses-install" and not error:
        error = inst
    es = error_slug(slug, error, taken)
    if es:
        taken.add(es)
    fix = {
        "alias": "not-needed" if latest and latest["pass"] else "pass" if checks.get("alias", {}).get("pass") else "fail",
        "forced": ("pass" if checks["forced"]["pass"] else "fail") if "forced" in checks else "not-needed",
    }
    for m in ("ts7_route", "ts6", "next"):
        if m in checks:
            fix[m] = "pass" if checks[m]["pass"] else "fail"
    pre = None
    if "next" in checks:
        n = checks["next"]
        pre = {"version": n.get("tool_version") or meta.get("next_spec"), "tag": meta.get("next_tag"),
               "peer_typescript": n.get("peer_typescript") or "", "error": None if n["pass"] else run_error(n)}
    out_checks = {}
    for m in MODES:
        if m not in checks:
            continue
        c = checks[m]
        out_checks[m] = {
            "install_exit": c["install"]["exit"], "eresolve": c["install"].get("eresolve", False),
            "peer_warning": c["install"].get("peer_warning", False),
            "legacy_peer_deps": c["install"].get("legacy_peer_deps", m == "forced"), "run_exit": (c.get("run") or {}).get("exit"),
            "missing": (c.get("run") or {}).get("missing") or [], "pass": c["pass"],
            "typescript": (c.get("typescript") or {}).get("version") or None,
        }
    pkg = meta.get("package") or any_check["package"]
    name = meta.get("name") or pkg
    ftext = fix_text(verdict, pkg, fix, ts, bool(checks.get("alias", {}).get("install", {}).get("legacy_peer_deps")), checks.get("ts6"),
                     meta.get("ts7_route"), "alias" in checks and not checks["alias"]["pass"])
    if pre and fix["next"] == "pass" and ftext:
        flag = " --legacy-peer-deps" if out_checks["next"]["legacy_peer_deps"] else ""
        ftext = f"{ftext.rstrip('.')}. {next_text(pre, ts, True)}: npm i -D {pkg}@{pre['version']} typescript@latest{flag}"
    return {
        "slug": slug, "name": name, "package": pkg, "category": meta.get("category", "other"),
        "tool_version": first("tool_version"), "peer_typescript": first("peer_typescript"), "uses_ts_api": uses,
        "what_is_tested": meta.get("what_is_tested", ""), "command": meta.get("command") or any_check["command"],
        "verdict": verdict, "verdict_text": verdict_text(verdict, name, ts, checks, own),
        "error": error, "error_slug": es, "install_error": inst, "own_typescript": own,
        "fix": fix, "fix_text": ftext, "ts7_route": meta.get("ts7_route"), "next": pre,
        "checks": out_checks, "logs": {m: tail(checks[m]) for m in MODES if m in checks},
        "since": prev["since"] if prev and prev.get("verdict") == verdict and prev.get("since") else today,
        "tested_at": any_check.get("at"),
    }


def keep_next(entry, prev):
    """The network failed in the pre-release check only: carry over what the previous matrix said about it."""
    if prev and (prev.get("fix") or {}).get("next") and entry["fix"]["alias"] != "not-needed":
        entry["next"], entry["fix"]["next"] = prev.get("next"), prev["fix"]["next"]
        entry["checks"]["next"] = (prev.get("checks") or {}).get("next")
        if (prev.get("logs") or {}).get("next"):
            entry["logs"]["next"] = prev["logs"]["next"]


def change_for(entry, prev, today):
    """The changes.json entry of this run for one tool, or None. At most one per tool and run."""
    ch = stable_change(entry, prev, today)
    now, before = entry["fix"].get("next"), ((prev or {}).get("fix") or {}).get("next")
    if now and now != before:
        text = next_text(entry["next"], (entry["checks"].get("latest") or {}).get("typescript"), now == "pass") + "."
        if not ch:
            ch = {"date": today, "slug": entry["slug"], "to": entry["verdict"], "tool_version": entry["tool_version"], "from": entry["verdict"],
                  "text": f"{entry['name']}: {text[0].lower() + text[1:]} The normal release {entry['tool_version']} is unchanged ({entry['verdict']})."}
        else:
            ch["text"] += " " + text
        ch["next"] = now
    return ch


def stable_change(entry, prev, today):
    base = {"date": today, "slug": entry["slug"], "to": entry["verdict"], "tool_version": entry["tool_version"]}
    label = f"{entry['name']} {entry['tool_version']}".strip()
    if not prev:
        return {**base, "from": None, "text": f"{label}: first tested. {entry['verdict_text']}"}
    if prev["verdict"] != entry["verdict"]:
        return {**base, "from": prev["verdict"], "text": f"{label}: changed from {prev['verdict']} to {entry['verdict']}. {entry['verdict_text']}"}
    if prev.get("tool_version") != entry["tool_version"]:
        return {**base, "from": prev["verdict"],
                "text": f"{entry['name']} {prev.get('tool_version')} -> {entry['tool_version']}: result unchanged ({entry['verdict']})."}
    return None


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        return default


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n")


def update_errors(errors, tools, day):
    """errors.json: every error address ever published, with the text and the release that last printed it. Nothing is removed."""
    for t in tools:
        key = t.get("error_slug")
        if not key or not t.get("error"):
            continue
        old = errors.get(key) or {}
        errors[key] = {"text": t["error"], "slug": t["slug"], "name": t["name"], "tool_version": t["tool_version"],
                       "typescript": ((t.get("checks") or {}).get("latest") or {}).get("typescript") or ((t.get("checks") or {}).get("forced") or {}).get("typescript"),
                       "verdict": t["verdict"], "first_seen": old.get("first_seen") or day, "last_seen": max(day, old.get("last_seen") or day)}
    return dict(sorted(errors.items()))


def collect(results_dir, data_dir, fixtures_dir, run_url="", now=None, os_label="ubuntu-24.04", readme_file=None):
    now = now or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today, data = now[:10], Path(data_dir)
    prev_matrix = read_json(data / "matrix.json", {})
    prev = {t["slug"]: t for t in prev_matrix.get("tools", [])}
    changes = read_json(data / "changes.json", [])
    errors = read_json(data / "errors.json", None)
    if errors is None:  # first run with this file: start from the last published matrix
        errors = update_errors({}, prev.values(), prev_matrix.get("generated_at", now)[:10])
    results = load_results(results_dir)
    metas = {f.parent.name: json.loads(f.read_text()) for f in sorted(Path(fixtures_dir).glob("*/tool.json"))}

    tools, new_changes, taken, fresh = [], [], set(), []
    for slug in sorted(set(metas) | set(results)):
        checks = dict(results.get(slug) or {})
        if slug not in metas:
            continue  # fixture was removed
        if metas[slug].get("category") not in CATEGORIES:
            print(f"warning: {slug}: unknown category {metas[slug].get('category')!r}, the site lists it under Other", file=sys.stderr)
        lost_next = "next" in checks and network_failure(checks["next"])
        if lost_next:
            del checks["next"]
        broken = not checks or "latest" not in checks or "alias" not in checks or any(network_failure(c) for c in checks.values())
        if broken:
            print(f"warning: {slug}: no complete result in this run" + (", keeping the previous one" if slug in prev else ""), file=sys.stderr)
            if slug in prev:
                old = dict(prev[slug], stale=True)
                tools.append(old)
                if old.get("error_slug"):
                    taken.add(old["error_slug"])
            continue
        others = {k for k, e in errors.items() if e.get("slug") != slug}  # an old address of another tool stays with that tool
        used = taken | others
        entry = build_entry(slug, checks, metas[slug], prev.get(slug), today, used)
        taken |= used - others
        if lost_next:
            print(f"warning: {slug}: no network in the pre-release check, keeping its previous result", file=sys.stderr)
            keep_next(entry, prev.get(slug))
        tools.append(entry)
        fresh.append(entry)
        ch = change_for(entry, prev.get(slug), today)
        if ch:
            new_changes.append(ch)
    if not fresh:
        raise SystemExit("no usable results, nothing written")

    def newest(mode, *keys):
        vals = []
        for slug, checks in results.items():
            v = checks.get(mode)
            for k in keys:
                v = (v or {}).get(k)
            if v:
                vals.append(v)
        return max(set(vals), key=vals.count) if vals else None

    alias_v = newest("alias", "typescript", "version")
    matrix = {
        "generated_at": now, "run_url": run_url,
        "environment": {
            "typescript_latest": newest("latest", "typescript", "version"),
            "alias": f"{newest('alias', 'typescript', 'name') or '@typescript/typescript6'}@{alias_v}",
            "node": newest("alias", "node"), "npm": newest("alias", "npm"), "os": os_label,
        },
        "counts": {v: sum(t["verdict"] == v for t in tools) for v in VERDICTS},
        "tools": tools,
    }
    data.mkdir(parents=True, exist_ok=True)
    write_json(data / "matrix.json", matrix)
    write_json(data / "changes.json", new_changes + changes)  # newest first
    write_json(data / "errors.json", update_errors(errors, fresh, today))
    if readme_file:
        readme.update(readme_file, matrix)

    hist = data / "history.csv"
    new_file = not hist.exists()
    with hist.open("a", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        if new_file:
            w.writerow(HISTORY_FIELDS)
        for t in fresh:
            ts = (t["checks"].get("latest") or {}).get("typescript") or (t["checks"].get("forced") or {}).get("typescript") or matrix["environment"]["typescript_latest"]
            w.writerow([today, t["slug"], t["tool_version"], ts, t["verdict"], t["fix"]["alias"], t["error_slug"] or ""])

    raw = data / "raw" / "latest"
    shutil.rmtree(raw, ignore_errors=True)
    for slug, checks in results.items():
        for mode, c in checks.items():
            d = raw / slug / mode
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(c["_file"], d / "result.json")
    return matrix


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("results")
    ap.add_argument("--data", default="data")
    ap.add_argument("--fixtures", default="fixtures")
    ap.add_argument("--readme", default="README.md")
    ap.add_argument("--run-url", default=os.environ.get("RUN_URL", ""))
    ap.add_argument("--now")
    a = ap.parse_args(argv)
    m = collect(a.results, a.data, a.fixtures, a.run_url, a.now, readme_file=a.readme)
    for t in m["tools"]:
        print(f"{t['slug']:34} {t['tool_version']:12} {t['verdict']:16} alias={t['fix']['alias']:5} {'next=' + t['fix']['next'] + ' ' if t['fix'].get('next') else ''}{t['error'] or ''}"[:220])
    print(json.dumps(m["counts"]))


if __name__ == "__main__":
    main()
