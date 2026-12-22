#!/usr/bin/env python3
"""Rewrites the matrix block of README.md from data/matrix.json (collect.py calls it on every run).

  usage: readme.py [--matrix data/matrix.json] [--readme README.md]

Only the text between the two marker comments changes. Python standard library only.
Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
"""
import argparse
import json
import sys
from pathlib import Path

SITE = "https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/"
START, END = "<!-- matrix:start -->", "<!-- matrix:end -->"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
LABELS = {  # verdict -> label in the table
    "works": "✅ Passed", "own-typescript": "✅ Passed, own TypeScript", "works-forced": "⚠️ Passed when forced",
    "crashes": "❌ Installs, then fails", "refuses-install": "❌ Install refused", "unclear": "❔ Not settled",
}


def cell(text):
    """Plain text for a table cell: data cannot add a column, a link or a tag."""
    text = " ".join(str(text or "").split())
    for a, b in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ("|", "\\|"), ("[", "\\["), ("]", "\\]"), ("`", "\\`"), ("*", "\\*"), ("_", "\\_")):
        text = text.replace(a, b)
    return text


def code(text):
    return "`" + " ".join(str(text or "").split()).replace("`", "'").replace("|", "\\|") + "`"


def fix_cell(t):
    fix, v = t.get("fix") or {}, t["verdict"]
    if v in ("works", "own-typescript"):
        return "Nothing to fix"
    if v == "unclear":
        return "Not known"
    legacy = lambda mode: " with `--legacy-peer-deps`" if ((t.get("checks") or {}).get(mode) or {}).get("legacy_peer_deps") else ""
    out = []
    if fix.get("alias") == "pass":
        out.append("TypeScript 6 alias" + legacy("alias"))
    if fix.get("ts7_route") == "pass":
        route = t.get("ts7_route") or {}
        config = (route.get("config") or {}).get("file")
        out.append("adding " + code(" ".join(route.get("extra_deps") or [])) + (f" and a {code(config)} entry" if config else "") + legacy("ts7_route"))
    if fix.get("next") == "pass" and t.get("next"):
        out.append("pre-release " + code(t["next"].get("version")) + legacy("next"))
    if fix.get("alias") != "pass" and fix.get("ts6") == "pass":
        out.append("`typescript@6`" + legacy("ts6"))
    if v == "works-forced":
        out.append("`--legacy-peer-deps`")
    return " or ".join(out) or "None found"


def block(matrix):
    tools = sorted(matrix.get("tools") or [], key=lambda t: (t.get("name") or t["slug"]).lower().lstrip("@"))
    env, counts = matrix.get("environment") or {}, {v: sum(t["verdict"] == v for t in tools) for v in LABELS}
    y, m, d = matrix["generated_at"][:10].split("-")
    lines = [
        f"**{len(tools)} tools, last full run {int(d)} {MONTHS[int(m) - 1]} {y}, `typescript@{env.get('typescript_latest') or '7.1'}`.** "
        + " · ".join(f"{LABELS[v]}: {n}" for v, n in counts.items() if n),
        "", "| Tool | Version | Result | Fix that worked |", "|---|---|---|---|",
    ]
    for t in tools:
        lines.append(f"| [{cell(t.get('name') or t['slug'])}]({SITE}tools/{t['slug']}/) | {cell(t.get('tool_version') or 'unknown')} | {LABELS.get(t['verdict'], LABELS['unclear'])} | {fix_cell(t)} |")
    return "\n".join(lines)


def update(path, matrix):
    """Replace the block. Returns False (and changes nothing) when the markers are not there exactly once, in order."""
    path = Path(path)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        print(f"warning: {path}: no matrix markers, README not changed", file=sys.stderr)
        return False
    head, rest = text.split(START)
    path.write_text(f"{head}{START}\n{block(matrix)}\n{END}{rest.split(END)[1]}", encoding="utf-8")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--matrix", default="data/matrix.json")
    ap.add_argument("--readme", default="README.md")
    a = ap.parse_args(argv)
    return 0 if update(a.readme, json.loads(Path(a.matrix).read_text(encoding="utf-8"))) else 1


if __name__ == "__main__":
    sys.exit(main())
