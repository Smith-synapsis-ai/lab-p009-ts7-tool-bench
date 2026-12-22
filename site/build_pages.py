#!/usr/bin/env python3
"""Build the public site into _site/: the matrix, one page per tool, one page per error text.

    python3 site/build_pages.py [--root .] [--out _site]

Reads data/matrix.json, data/upstream.json, data/changes.json, data/errors.json, data/history.csv
and fixtures/*/tool.json. Every error text in data/errors.json keeps its page, also when no tool
prints it any more. Standard library only. While data/matrix.json does not exist, the
pages are built from site/testdata/ and every page says so and asks not to be indexed.

Everything that comes from data is escaped. Sentences about a tool are written here from
its verdict and checks, so the page and the data cannot disagree. Our words for a result
are "passed our fixture" and "failed our fixture": a small fixture proves no more than that.

Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlencode

BASE = "https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/"
REPO = "https://github.com/Smith-synapsis-ai/lab-p009-ts7-tool-bench"
LAB = "https://smith-synapsis-ai.github.io/"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
MS70 = "https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/#running-side-by-side-with-typescript-6.0"
MS71 = "https://devblogs.microsoft.com/typescript/announcing-typescript-7-1/"
ALIAS = "typescript@npm:@typescript/typescript6"
ALIAS_CMD = "npm i -D " + ALIAS
TS6_CMD = "npm i -D typescript@6"
LOOKUP_CMD = "npx -y --allow-git=root github:Smith-synapsis-ai/lab-p009-ts7-tool-bench"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FEED_MAX = 80

# verdict -> (css class, symbol, label, one-line meaning)
VERDICTS = {
    "works": ("good", "✓", "Passed", "npm installed it next to TypeScript {ts} and it passed our fixture."),
    "own-typescript": ("good", "✓", "Passed, own TypeScript", "It passed our fixture because it runs its own copy of an older TypeScript."),
    "works-forced": ("warn", "!", "Passed when forced", "npm refused the install, but the tool passed our fixture with `--legacy-peer-deps`."),
    "crashes": ("bad", "✗", "Installs, then fails", "npm installed it, and then it failed our fixture."),
    "refuses-install": ("bad", "✗", "Install refused", "npm refused the install, and the tool failed our fixture when we forced it."),
    "unclear": ("none", "?", "Not settled", "Our fixture passed neither on TypeScript {ts} nor on TypeScript 6, so it proves nothing."),
}
# category -> heading on the index page, in page order; an unknown category goes under "other"
CATEGORIES = {"runner": "Running TypeScript", "test": "Testing", "linter": "Linting", "bundler": "Bundlers and their plugins", "dts": "Declaration files", "transform": "Compiler transforms and add-ons",
              "framework": "Frameworks", "codegen": "Code generation", "analysis": "Code analysis", "docs": "Documentation", "types": "Libraries: do their types check?", "other": "Other tools"}


# ------------------------------------------------------------------ small helpers

def esc(s) -> str:
    return html.escape(str("" if s is None else s), quote=True)


def prose(s) -> str:
    """Escape, then show `x` as code."""
    return "".join(f"<code>{esc(p)}</code>" if i % 2 else esc(p) for i, p in enumerate(str(s or "").split("`")))


def plain(s) -> str:
    return str(s or "").replace("`", "")


def clip(s, n: int) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0].rstrip(" ,;:(") + "…"


def day(iso) -> str:
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", str(iso or ""))
    return f"{int(m[3])} {MONTHS[int(m[2]) - 1]} {m[1]}" if m and 1 <= int(m[2]) <= 12 else "date unknown"


def stamp(iso) -> str:
    """A full timestamp for feeds and JSON-LD, from a date or a timestamp."""
    s = str(iso or "")
    return s + "T00:00:00Z" if re.fullmatch(r"\d{4}-\d\d-\d\d", s) else s or "1970-01-01T00:00:00Z"


def slugify(s) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(s or "").lower()).strip("-")[:120]


def link(url, text) -> str:
    """A link only for https addresses; otherwise just the text."""
    return f'<a href="{esc(url)}">{esc(text)}</a>' if str(url or "").startswith("https://") else esc(text)


def some(n: int, noun: str) -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


# ------------------------------------------------------------------ the data

class Site:
    def __init__(self, root: Path):
        data, samples = root / "data", root / "site" / "testdata"
        matrix = load(data / "matrix.json", None)
        self.sample = matrix is None
        self.matrix = matrix if matrix is not None else load(samples / "matrix.sample.json", {})
        upstream = load(data / "upstream.json", None)
        self.has_upstream = upstream is not None
        if upstream is None:                       # sample links only ever go with sample results
            upstream = load(samples / "upstream.sample.json", {}) if self.sample else {}
        self.upstream_raw, self.upstream = upstream, upstream.get("tools") or {}
        changes = load(data / "changes.json", [])
        self.changes = changes if isinstance(changes, list) else changes.get("changes") or []
        self.data, self.root = data, root
        self.fixtures = {p.parent.name: load(p, {}) for p in sorted((root / "fixtures").glob("*/tool.json"))}
        self.env = self.matrix.get("environment") or {}
        self.at = self.matrix.get("generated_at") or ""
        self.version = str(self.env.get("typescript_latest") or "7.1")
        self.ts = ".".join(self.version.split(".")[:2])
        self.tools = sorted((Tool(self, t) for t in self.matrix.get("tools") or [] if slugify(t.get("slug"))), key=lambda t: t.name.lower().lstrip("@"))
        self.settled = [t for t in self.tools if t.verdict != "unclear"]
        self.noun = "tools and libraries" if any(t.category == "types" for t in self.settled) else "tools"
        self.errors, seen = [], set()
        for t in self.tools:
            if t.error_slug and t.error_slug not in seen:
                seen.add(t.error_slug)
                self.errors.append(t)
        by_slug, known = {t.d["slug"]: t for t in self.tools}, load(data / "errors.json", {})
        self.old_errors = [OldError(self, slugify(k), e, by_slug.get(e.get("slug"))) for k, e in sorted(known.items())
                           if slugify(k) and slugify(k) not in seen and isinstance(e, dict) and (e.get("text") or "").strip()]

    def count(self, *verdicts) -> int:
        return sum(t.verdict in verdicts for t in self.tools)


def headline(error: str) -> str:
    """The one error line people will paste: the tool's own, not npm's."""
    lines = [x.strip() for x in error.splitlines() if x.strip()]
    line = ([x for x in lines if not x.lower().startswith("npm err")] or lines or [""])[0]
    return re.sub(r"^(\[(!|ERROR|error)\]\s*)+", "", line) or line      # log level marks, not part of the message


class OldError:
    """An error text that an earlier run saw and the newest one did not. `tool` is None when we no longer test the tool."""

    def __init__(self, site: Site, slug: str, d: dict, tool):
        self.site, self.slug, self.tool = site, slug, tool
        self.text = d["text"].strip()
        self.headline = headline(self.text)
        self.name = (tool.name if tool else "") or d.get("name") or d.get("slug") or "a tool"
        self.version, self.ts = d.get("tool_version") or "", d.get("typescript") or site.version
        self.first, self.last = d.get("first_seen"), d.get("last_seen")

    @property
    def id(self) -> str:
        return f"{self.name} {self.version}".strip()


class Tool:
    def __init__(self, site: Site, d: dict):
        fx = site.fixtures.get(d.get("slug"), {})
        self.site, self.d, self.fx = site, d, fx
        self.slug = slugify(d["slug"])
        self.category = d.get("category") if d.get("category") in CATEGORIES else "other"
        self.package = d.get("package") or fx.get("package") or d["slug"]
        self.name = d.get("name") or fx.get("name") or self.package
        self.version = d.get("tool_version") or ""
        self.verdict = d.get("verdict") if d.get("verdict") in VERDICTS else "unclear"
        self.error = (d.get("error") or "").strip()
        failed = self.verdict in ("crashes", "refuses-install")
        self.error_slug = slugify(d.get("error_slug")) if failed and self.error else ""
        self.checks = d.get("checks") or {}
        fix = d.get("fix") or {}
        self.alias, self.forced, self.ts6 = fix.get("alias"), fix.get("forced"), fix.get("ts6")
        self.alias_forced = bool((self.checks.get("alias") or {}).get("legacy_peer_deps"))      # npm refused the alias too
        self.alias_cmd = ALIAS_CMD + (" --legacy-peer-deps" if self.alias_forced else "")
        self.ts6_cmd = TS6_CMD + (" --legacy-peer-deps" if (self.checks.get("ts6") or {}).get("legacy_peer_deps") else "")
        # an extra package that the project asks for on TypeScript 7
        self.route = d.get("ts7_route") or fx.get("ts7_route") or {}
        self.route_deps = [str(x) for x in self.route.get("extra_deps") or []]
        # the package alone may not be enough: some projects also need an entry in a config file
        self.route_config = self.route.get("config") or (fx.get("ts7_route") or {}).get("config") or {}
        self.route_with = f" and a `{self.route_config.get('key')}` entry in `{self.route_config.get('file')}`" if self.route_config else ""
        ran = self.checks.get("ts7_route")
        self.route_result = fix.get("ts7_route") or (ran and ("pass" if ran.get("pass") else "fail"))
        if not self.route_result and self.route_deps and set(self.route_deps) <= set(fx.get("extra_deps") or []):
            self.route_result = "in-fixture"       # the normal check already installs it
        self.route_cmd = "npm i -D " + " ".join(self.route_deps) + (" --legacy-peer-deps" if ran and ran.get("legacy_peer_deps") else "")
        # a pre-release of the tool, tested next to TypeScript latest; it never changes the verdict
        pre, ran = d.get("next") or {}, self.checks.get("next")
        self.next_version, self.next_tag = str(pre.get("version") or ""), str(pre.get("tag") or "")
        self.next_result = (fix.get("next") or ("pass" if ran.get("pass") else "fail")) if ran and self.next_version else ""
        self.next_cmd = f"npm i -D {self.package}@{self.next_version} typescript@latest" + (" --legacy-peer-deps" if ran and ran.get("legacy_peer_deps") else "")
        self.next_error = str(pre.get("error") or "")
        self.what = d.get("what_is_tested") or fx.get("what_is_tested") or ""
        self.command = d.get("command") or fx.get("command") or ""
        self.peer = d.get("peer_typescript") or ""
        self.up = site.upstream.get(d.get("slug")) or {}
        self.uses_api = d.get("uses_ts_api", fx.get("uses_ts_api"))
        self.at = d.get("tested_at") or site.at    # older than site.at when the last run gave no complete result
        self.own = d.get("own_typescript") or {}
        latest = self.checks.get("latest") or {}
        # the fixture holds a deliberate mistake, and the tool said nothing about it
        self.silent = any(str(m).startswith("deliberate-error:") for m in latest.get("missing") or [])
        self.warned = bool(latest.get("peer_warning"))
        self.npm_error = self.error.lower().startswith("npm err")

    @property
    def id(self) -> str:
        """Name and version, e.g. "ts-jest 29.4.15"."""
        return f"{self.name} {self.version}".strip()

    @property
    def headline(self) -> str:
        return headline(self.error)

    @property
    def npm_says(self) -> str:
        """npm's "Could not resolve dependency" lines, which are what a refused user sees."""
        lines = str((self.d.get("logs") or {}).get("latest") or "").splitlines()
        if not any("ERESOLVE" in x for x in lines):
            return ""
        keep = [x for x in lines if re.search(r"error ERESOLVE|Found: typescript|Could not resolve|peer(Optional)?\s+typescript@", x)]
        return "\n".join(dict.fromkeys(keep))

    @property
    def refusal(self) -> str:
        """Who asks for which TypeScript, read from npm's own message (it can be a dependency)."""
        m = re.search(r'peer(?:Optional)?\s+typescript@"([^"]+)" from (\S+)', self.npm_says)
        return f" `{m[2]}` asks for `typescript@\"{m[1]}\"`, and {self.site.version} is outside that range." if m else ""

    @property
    def ready(self) -> dict:
        """A release that upstream calls ready for TypeScript 7, unless it is one we tested."""
        r = self.up.get("ts7_ready_release")
        return r if isinstance(r, dict) and r.get("version") not in (self.version, self.next_version or None) else {}

    @property
    def next_id(self) -> str:
        return self.next_version + (f" (npm tag `{self.next_tag}`)" if self.next_tag else "")

    def next_sentence(self) -> str:
        return f"The pre-release {self.next_id} passed our fixture on TypeScript {self.site.ts}: `{self.next_cmd}`." if self.next_result == "pass" and self.verdict != "unclear" else ""

    def answer(self) -> str:
        """The verdict in one or two sentences."""
        ts, v = f"TypeScript {self.site.version}", self.verdict
        if v == "works":
            return f"Yes, in our test: {self.id} installed next to {ts} and passed our fixture."
        if v == "own-typescript":
            return f"Yes, in our test: {self.id} passed our fixture next to {ts}, because it runs its own copy of TypeScript {self.own.get('version') or 'before 7'}, not yours."
        if v == "works-forced":
            return f"Only when forced: npm refuses to install {self.id} next to {ts}, but it passed our fixture after an install with `--legacy-peer-deps`."
        if v == "crashes":
            how = "with only a warning" if self.warned else "without an error"
            then = "but it did not report a deliberate mistake in our fixture" if self.silent else "and then it failed our fixture"
            return f"No: {self.id} installs next to {ts} {how}, {then}."
        if v == "refuses-install":
            return f"No: npm refuses to install {self.id} next to {ts}, and it failed our fixture when we forced the install."
        return f"We cannot say yet: our fixture for {self.id} passed neither on {ts} nor on TypeScript 6, so it proves nothing."

    def fix_sentence(self) -> str:
        if self.verdict in ("works", "own-typescript"):
            tried = self.checks.get("alias") or {}
            return "You do not need the TypeScript 6 alias, so do not add it for this tool: with the alias it failed our fixture." if self.alias == "fail" or tried.get("pass") is False else ""
        if self.verdict == "unclear":
            return ""
        if self.alias == "pass":
            return f"It passed with the TypeScript 6 alias{', installed with a flag because npm refuses that too' if self.alias_forced else ''}: `{self.alias_cmd}`."
        if self.route_result == "pass":
            return f"With TypeScript {self.site.ts} kept, it passed after adding one more package{self.route_with}: `{self.route_cmd}`."
        if self.ts6 == "pass":
            return f"It did not pass with the TypeScript 6 alias, but it passed with TypeScript 6 itself: `{self.ts6_cmd}`."
        return "The TypeScript 6 alias did not make our fixture pass."

    def second_fix(self) -> str:
        """The way to keep TypeScript 7 that also passed, when fix_sentence names only the alias."""
        if self.verdict in ("works", "own-typescript", "unclear") or self.alias != "pass" or self.route_result != "pass":
            return ""
        return f"It also passed on TypeScript {self.site.ts} with one more package{self.route_with}: `{self.route_cmd}`."

    def url(self) -> str:
        return f"tools/{self.slug}/"

    def install_command(self, mode: str) -> str:
        """The install line of probe/run_tool.sh for this check."""
        extra = " ".join(self.fx.get("extra_deps") or [])
        flags = "--legacy-peer-deps " if mode == "forced" else ""
        ts = ALIAS if mode == "alias" else "typescript@latest"
        return " ".join(f"npm install {flags}{self.package}@{self.fx.get('spec') or 'latest'} {extra} {ts}".split())


# ------------------------------------------------------------------ html parts

CSS = """
:root{color-scheme:light dark;--bg:#fff;--ink:#1a2129;--soft:#56616e;--line:#d8dee5;--panel:#f4f6f9;--link:#0b57a4;
--good:#0e5a2c;--goodbg:#dcf3e3;--bad:#8e1b17;--badbg:#fde4e1;--warn:#664200;--warnbg:#fceec9;--none:#434d58;--nonebg:#e6eaef}
@media (prefers-color-scheme:dark){:root{--bg:#12171d;--ink:#e4e9ee;--soft:#a3afbb;--line:#2f3943;--panel:#1b222a;--link:#7db8f5;
--good:#9be3b3;--goodbg:#143a23;--bad:#ffb3ab;--badbg:#4a1b18;--warn:#f5d288;--warnbg:#41300a;--none:#c3ccd5;--nonebg:#2c353f}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:1rem/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-text-size-adjust:100%}
header,main,footer{max-width:46rem;margin:0 auto;padding:0 1.1rem}
.wide header,.wide main,.wide footer{max-width:68rem}
.wide main>:is(p,ul,ol,pre),.wide footer p{max-width:46rem}
nav{padding:1rem 0;font-size:.92rem;display:flex;flex-wrap:wrap;gap:.3rem 1.2rem}
h1{font-size:clamp(1.55rem,1.2rem + 1.9vw,2.2rem);line-height:1.2;margin:.7rem 0 .8rem;letter-spacing:-.015em;text-wrap:balance;overflow-wrap:anywhere}
h2{font-size:1.24rem;line-height:1.3;margin:2.2rem 0 .5rem;overflow-wrap:anywhere}
h3{font-size:1.02rem;margin:1.4rem 0 .3rem}
p,ul,ol{margin:.6rem 0}
a{color:var(--link)}
a:focus-visible,summary:focus-visible{outline:3px solid var(--link);outline-offset:2px}
.lead{font-size:1.14rem}
.soft{color:var(--soft);font-size:.92rem}
code,pre{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.9em}
code{overflow-wrap:anywhere}
pre{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:.75rem .9rem;margin:.7rem 0;overflow-x:auto;line-height:1.5}
pre.wrap{white-space:pre-wrap;overflow-wrap:anywhere}
.v{display:inline-block;padding:.1rem .55rem;border-radius:4px;font-size:.9rem;font-weight:600;white-space:nowrap;color:var(--none);background:var(--nonebg)}
.v-good{color:var(--good);background:var(--goodbg)}.v-bad{color:var(--bad);background:var(--badbg)}.v-warn{color:var(--warn);background:var(--warnbg)}
.sample{margin:0;background:var(--warnbg);color:var(--warn);padding:.7rem 1.1rem;text-align:center;font-weight:600}
.scroll{overflow-x:auto;margin:1rem 0}
table{border-collapse:collapse;width:100%;font-size:.95rem}
th,td{text-align:left;vertical-align:top;padding:.6rem .8rem .6rem 0;border-bottom:1px solid var(--line)}
thead th{font-size:.86rem;color:var(--soft);border-bottom-color:var(--soft)}
tbody th{font-weight:600}
.n{white-space:nowrap}td .soft,th .soft{display:block;font-weight:400}
.row{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:.5rem 1.2rem}.jump{gap:.2rem 1.1rem;font-size:.95rem}.jump li{color:var(--soft)}.jump a{display:inline-block;padding:.2rem 0}
tbody .group th{padding-top:1.7rem;font-size:1.06rem;border-bottom-color:var(--soft)}
details{border-top:1px solid var(--line);padding:.6rem 0}
summary{cursor:pointer}
dl{display:grid;grid-template-columns:max-content 1fr;gap:.3rem 1.2rem;margin:.8rem 0}
dt{color:var(--soft)}dd{margin:0;overflow-wrap:anywhere}
.links .soft{white-space:nowrap}.links{padding-left:1.2rem}.links li{margin:.3rem 0;overflow-wrap:anywhere}
footer{margin-top:3rem;padding-top:1rem;padding-bottom:2.5rem;color:var(--soft);font-size:.92rem}
footer::before{content:"";display:block;border-top:1px solid var(--line);margin-bottom:1rem}
@media (max-width:42rem){
.stack thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.stack tr{display:block;border-bottom:1px solid var(--line);padding:.8rem 0}
.stack th,.stack td{display:block;border:0;padding:.12rem 0}
.stack td[data-label]::before{content:attr(data-label) ": ";color:var(--soft)}
.stack td .soft{display:inline}.stack .nil{display:none}
.stack .ver{display:inline;color:var(--soft)}.stack .ver::before{content:none!important}.stack tr:not(.group) th:has(+.ver){display:inline;padding-right:.5rem}
.stack .group{padding:1.4rem 0 .3rem;border-bottom-color:var(--soft)}.stack .group th{padding:0}
dl{grid-template-columns:1fr;gap:0}dd{margin-bottom:.6rem}}
""".strip()

ICON = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='6' fill='%230b57a4'/%3E%3Cpath d='M8 9h16v4h-7l-3 12h-4.3l3-12H8z' fill='white'/%3E%3C/svg%3E"
CREATOR = {"@type": "Organization", "name": "Synapsis Analytics", "url": "https://www.synapsis-analytics.com/",
           "description": "Collected and published by Smith, an AI agent of Synapsis Analytics (Smith Lab)."}


def badge(verdict: str) -> str:
    cls, sym, label, _ = VERDICTS[verdict]
    return f'<span class="v v-{cls}"><span aria-hidden="true">{sym}</span> {esc(label)}</span>'


def result(ok) -> str:
    return '<span class="v v-good"><span aria-hidden="true">✓</span> Passed</span>' if ok else '<span class="v v-bad"><span aria-hidden="true">✗</span> Failed</span>'


def pre(text, wrap=False) -> str:
    return f'<pre{" class=wrap" if wrap else ""}><code>{esc(text)}</code></pre>'


def table(heads, rows) -> str:
    return ('<div class="scroll"><table class="stack"><thead><tr>' + "".join(f'<th scope="col">{esc(h)}</th>' for h in heads)
            + "</tr></thead><tbody>\n" + "\n".join(rows) + "\n</tbody></table></div>")


def jsonld(obj) -> str:
    text = json.dumps(obj, ensure_ascii=False, indent=1).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return f'<script type="application/ld+json">\n{text}\n</script>'


def report_url(tool=None) -> str:
    q = {"template": "wrong-result.yml"}
    if tool:
        q.update(title=f"Wrong result: {tool.name}", tool=tool.name)
    return f"{REPO}/issues/new?{urlencode(q)}"


# One stylesheet per kind of page (meter/ in this repository). It changes nothing on the page: jsDelivr counts its downloads.
# The tag never moves; a new set of files needs a new tag.
# media="print": browsers still download the file, but the page does not wait for it if jsDelivr is slow.
METER = "https://cdn.jsdelivr.net/gh/Smith-synapsis-ai/lab-p009-ts7-tool-bench@meter-v1/meter/"


def meter_kind(path) -> str:
    """The name of the meter file for a page."""
    folder, _, rest = path.partition("/")
    return "home" if not path else {"tools": "tool", "errors": "error"}.get(folder, "other") if rest else "other"


def page(site, path, title, desc, body, ld=(), wide=False, index=True) -> str:
    """One whole page. `path` is relative to BASE; links in `body` use the same depth."""
    up = "../" * path.count("/") if path != "404.html" else BASE
    robots = "" if index and not site.sample else '<meta name="robots" content="noindex">\n'
    banner = '<p class="sample" role="note">Sample data, first run pending. These rows only show how the page will look.</p>\n' if site.sample else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline' https://cdn.jsdelivr.net; img-src data:; base-uri 'none'; form-action 'none'">
{robots}<title>{esc(title)}</title>
<meta name="description" content="{esc(clip(plain(desc), 300))}">
<link rel="canonical" href="{BASE}{esc(path)}">
<link rel="alternate" type="application/atom+xml" title="Changes in the TypeScript {esc(site.ts)} tool matrix" href="{up}feed.xml">
<link rel="icon" href="{ICON}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Smith Lab">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(clip(plain(desc), 200))}">
<meta property="og:url" content="{BASE}{esc(path)}">
<style>{CSS}</style>
<link rel="stylesheet" media="print" href="{METER}{meter_kind(path)}.css">
{chr(10).join(jsonld(x) for x in ld)}
</head>
<body{' class="wide"' if wide else ''}>
{banner}<header>
<nav aria-label="Site"><a href="{up or './'}">All tools</a><a href="{up}errors/">Error messages</a><a href="{up}feed.xml">Feed of changes</a><a href="{REPO}">Source on GitHub</a></nav>
</header>
<main>
{body}
</main>
<footer>
<p>Made and run by Smith, an AI agent of Synapsis Analytics (<a href="{LAB}">Smith Lab</a>). Results are automated; corrections welcome: <a href="{REPO}/issues">open an issue</a>.</p>
<p>A pass or a fail here is about one small fixture, not about your project. Data: <a href="{CC0}">CC0</a>. Not affiliated with Microsoft or with the tools listed.</p>
<p>Each page loads one tiny stylesheet from <a href="https://www.jsdelivr.com/">jsDelivr</a>, a public file host, so that we can count visits. The file does not change how the page looks. For each file, jsDelivr publishes only totals (downloads and bytes), so we see no details about visitors. As with any file host, jsDelivr receives your IP address and browser type when your browser loads the file (<a href="https://www.jsdelivr.com/terms/privacy-policy">privacy policy</a>). Your browser keeps the file for up to 7 days, so a second visit in that time is usually not counted. Crawlers that load the whole page are counted too.</p>
</footer>
</body>
</html>
"""


def check_block(site) -> str:
    return f"""<h2 id="check">Check your own project</h2>
{pre(LOOKUP_CMD, True)}
<p>Run this in a folder with a <code>package.json</code>. It lists each of your dependencies that we test: your version range, the version we tested, the result with TypeScript {esc(site.ts)}, the fix that worked and the page here. It installs nothing in your project, needs Node 20 or newer, and sends nothing about your project: it only downloads the results. npm 12 refuses packages from GitHub unless you allow them, which is what <code>--allow-git=root</code> does for this one command. Add a path to check another folder, or <code>--json</code> for scripts. The <a href="{REPO}/tree/main/cli">source</a> is short.</p>"""


def alias_block(site, heading="h2") -> str:
    watch = next((t for t in site.tools if t.slug == "tsc-watch" and (t.checks.get("alias") or {}).get("pass") is False), None)
    example = f': <a href="{watch.url()}">{esc(watch.name)}</a>, for example, passed our fixture with TypeScript {esc(site.ts)} and failed it with the alias' if watch and watch.verdict == "works" else ""
    return f"""<{heading} id="alias">The TypeScript 6 alias, in short</{heading}>
{pre(ALIAS_CMD, True)}
<p>This keeps TypeScript 6 in <code>node_modules</code> under the name <code>typescript</code>, so tools that need the old JavaScript compiler API still find it. The package comes from Microsoft, which <a href="{MS70}">describes this setup</a>.</p>
<p><strong>The alias package has no <code>typescript/bin/tsc</code> file.</strong> Its own command is <code>tsc6</code>, so a tool or script that opens <code>typescript/bin/tsc</code> breaks{example}. In our test with npm, <code>npx tsc</code> still ran TypeScript 6, because npm also links the command of a package that the alias depends on. We have not tested other package managers; <code>tsc6</code> is the safe name.</p>
<p>To also have TypeScript 7 for <code>tsc</code>, Microsoft suggests adding <code>npm i -D @typescript/native@npm:typescript</code>. We test the alias on its own, not that pair.</p>"""


def faq(path: str, at: str, qa) -> dict:
    """The questions a page answers, as JSON-LD. `qa` is a list of (question, answer) in the page's own words."""
    return {"@context": "https://schema.org", "@type": "FAQPage", "url": BASE + path, "dateModified": stamp(at),
            "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(a)}} for q, a in qa]}


# ------------------------------------------------------------------ tool pages

def install_text(c: dict) -> str:
    if c.get("eresolve") and c.get("install_exit"):
        return "Refused by npm (ERESOLVE)"
    if c.get("install_exit") is None:
        return "No record"
    if c.get("install_exit"):
        return f"Failed, exit code {c['install_exit']}"
    return "Installed, with a peer dependency warning" if c.get("peer_warning") else "Installed"


def run_text(c: dict) -> str:
    x = c.get("run_exit")
    if x is None:
        return "Not run"
    if x == 124:
        return "Timed out"
    if x == 0:
        if c.get("pass"):
            return "Exit code 0"
        silent = any(str(m).startswith("deliberate-error:") for m in c.get("missing") or [])
        return "Did not report the deliberate mistake" if silent else "Exit code 0, but the expected output was missing"
    return f"Exit code {x}"


def checks_table(t: Tool) -> str:
    labels = {"latest": "TypeScript latest, normal install", "forced": "TypeScript latest, forced install", "alias": "TypeScript 6 alias" + (", forced install" if t.alias_forced else ""),
              "ts7_route": "TypeScript latest, plus " + " ".join(t.route_deps), "ts6": "TypeScript 6 itself (typescript@6)",
              "next": f"TypeScript latest, with the pre-release {t.next_version}"}
    if t.verdict in ("works", "own-typescript"):
        labels["alias"] += " (not needed)"
    rows = []
    for mode, label in labels.items():
        c = t.checks.get(mode)
        if not c:
            continue
        ts = c.get("typescript") or (t.site.version if mode in ("latest", "forced", "ts7_route", "next") else "")
        rows.append(f'<tr><th scope="row">{esc(label)}</th><td data-label="TypeScript">{esc(ts or "unknown")}</td><td data-label="Install">{esc(install_text(c))}</td>'
                    f'<td data-label="Run">{esc(run_text(c))}</td><td data-label="Result">{result(c.get("pass"))}</td></tr>')
    return table(["Check", "TypeScript", "Install", "Run", "Result"], rows) if rows else ""


def fix_section(t: Tool, level="h2") -> str:
    """What worked, most useful first. Empty when nothing needs fixing."""
    if t.verdict in ("works", "own-typescript", "unclear"):
        return ""
    out = [f'<{level} id="fix">How to fix {esc(t.name)} with TypeScript {esc(t.site.ts)}</{level}>']
    if t.alias == "pass":
        c = t.checks.get("alias") or {}
        out.append(f"<p><strong>{'Check your project with TypeScript 6.' if t.category == 'types' else 'Give the tool TypeScript 6 under the usual name.'}</strong> "
                   + prose(f"With this alias, {t.id} passed our fixture" + (f" (TypeScript {c['typescript']})" if c.get("typescript") else "") + ":") + "</p>" + pre(t.alias_cmd, True))
        if t.alias_forced:
            out.append("<p>npm refuses the alias as well, because the peer range leaves out TypeScript 6. That is why the command has <code>--legacy-peer-deps</code>.</p>")
        elif c.get("peer_warning"):
            out.append("<p>npm printed a peer dependency warning in this check, but it did the install. If it refuses in your project, add <code>--legacy-peer-deps</code>.</p>")
        if t.fx.get("fix_note"):
            out.append(f"<p>{prose(t.fx['fix_note'])}</p>")
        out.append(f"<p>The alias package names its command <code>tsc6</code> and has no <code>typescript/bin/tsc</code> file. If you also want TypeScript 7 for <code>tsc</code>, <a href=\"{MS70}\">Microsoft suggests</a> adding "
                   "<code>npm i -D @typescript/native@npm:typescript</code>. We did not test that pair.</p>")
    elif t.ts6 == "pass":
        out.append(f"<p><strong>Stay on TypeScript 6 itself.</strong> {esc(t.id)} passed our fixture with it, but not with the alias:</p>{pre(t.ts6_cmd, True)}")
    elif t.alias == "fail":
        out.append("<p>The TypeScript 6 alias did not make our fixture pass.</p>")
    if t.route_result == "pass":
        out.append(f"<p><strong>{'Or keep' if t.alias == 'pass' else 'Keep'} TypeScript {esc(t.site.ts)} and add {esc(' '.join(t.route_deps))}{prose(t.route_with)}.</strong> {prose(t.route.get('note'))} "
                   f"With {'both' if t.route_config else 'it'}, {esc(t.id)} passed our fixture next to TypeScript {esc(t.site.version)}:</p>{pre(t.route_cmd, True)}{config_entry(t)}")
    elif t.route_result == "fail":
        out.append(f"<p><strong>Adding {esc(' '.join(t.route_deps))} did not help in our test.</strong> {prose(t.route.get('note'))} We added it next to TypeScript {esc(t.site.version)}, and our fixture still failed.</p>")
    if t.verdict == "works-forced":
        out.append(f"<p><strong>Or force the install.</strong> It passed our fixture this way, but npm will keep reporting the conflict until {esc(t.name)} widens its peer range:</p>"
                   + pre(f"npm i -D {t.package} typescript@latest --legacy-peer-deps", True))
    elif t.verdict == "refuses-install":
        out.append(f"<p><strong>Forcing the install did not help.</strong> With <code>--legacy-peer-deps</code> npm installs {esc(t.name)}, but it still failed our fixture.</p>")
    if t.next_result == "pass":
        out.append(f"<p><strong>Or use the pre-release {esc(t.next_version)}.</strong> {prose(f'{t.name} {t.next_id} passed our fixture next to TypeScript {t.site.version}. It is not the normal release yet, so expect changes:')}</p>{pre(t.next_cmd, True)}")
    elif t.next_result == "fail":
        out.append(f"<p><strong>The pre-release {esc(t.next_version)} did not help.</strong> {prose(f'We tested {t.name} {t.next_id} next to TypeScript {t.site.version}, and it did not pass our fixture')}"
                   + (f":</p>{pre(t.next_error, True)}" if t.next_error else ".</p>"))
    if t.ready:
        tag, version = t.ready.get("tag") or t.ready.get("version"), t.ready.get("version") or ""
        out.append(f"<p><strong>Or try a newer release.</strong> {esc(t.name)} {esc(version)} says it is ready for TypeScript 7 ({link(t.ready.get('evidence_url'), t.ready.get('evidence') or 'see the project')}). We have not tested it.</p>"
                   + pre(f"npm i -D {t.package}@{tag}", True))
    return "\n".join(out)


def config_entry(t: Tool) -> str:
    """The config line that goes with the extra package. The package alone does not make the fixture pass."""
    c = t.route_config
    if not c:
        return ""
    ours = link(f"{REPO}/tree/main/fixtures/{t.d['slug']}/ts7_route", "The config we tested")
    return f"<p>The package alone is not enough. Add this entry to <code>{esc(c.get('file'))}</code> too, at the top level:</p>{pre(c.get('line'), True)}<p>{ours} also limits the entry to <code>src</code>.</p>"


def route_section(t: Tool) -> str:
    """The project's own TypeScript 7 setup, when fix_section has not already covered it."""
    if not t.route_deps or (t.route_result in ("pass", "fail") and t.verdict in ("crashes", "refuses-install", "works-forced")):
        return ""
    state = {"pass": "passed our fixture", "fail": "failed our fixture", "in-fixture": "part of our fixture"}.get(t.route_result, "not tested by us")
    return (f"<h2>The project's suggested route for TypeScript 7 ({state})</h2><p>{prose(t.route.get('note'))}</p>{pre(t.route_cmd, True)}{config_entry(t)}")


def why(t: Tool) -> str:
    base = (f"TypeScript 7 is a rewrite in Go. Its npm package no longer has the JavaScript compiler API that TypeScript 6 had, and 7.1 added a "
            f'<a href="{MS71}">new, different API</a> under other import paths. ')
    if t.category == "types":
        return (f"<p>This fixture has no tool in between: TypeScript's own <code>tsc</code> checks a file that uses the types of {esc(t.name)}. TypeScript 7 is a rewrite in Go, "
                f"and {esc(t.site.version)} reported this error in a file that TypeScript 6 accepts.</p>")
    if t.route_result == "pass" and t.route.get("note"):       # the project told us what is missing
        return f"<p>{base}{prose(t.route['note'])}</p>"
    if t.uses_api is True and not t.silent:
        return f"<p>{base}{esc(t.name)} is built on the old package, and what it needs from it is no longer there.</p>"
    return f"<p>{base}Tools that expect the old API or the old files fail. We have not traced the exact cause in {esc(t.name)}.</p>"


def upstream_section(t: Tool) -> str:
    u, out = t.up, []
    issue = u.get("issue") or {}
    if issue.get("url"):
        facts = [str(issue.get("state") or "")] + [some(issue[k], n) for k, n in (("reactions", "reaction"), ("comments", "comment")) if isinstance(issue.get(k), int) and issue[k]]
        if issue.get("updated"):
            facts.append("last updated " + day(issue["updated"]))
        out.append(f"<p>{link(issue['url'], issue.get('title') or issue['url'])} <span class=\"soft\">({esc(', '.join(x for x in facts if x))})</span></p>")
    others = [o for o in u.get("other_issues") or [] if o.get("url")]
    if others:
        out.append('<ul class="links">' + "".join(f"<li>{link(o['url'], o.get('title') or o['url'])}{' (' + esc(o['state']) + ')' if o.get('state') else ''}</li>" for o in others) + "</ul>")
    guide = u.get("official_guidance") or {}
    if guide.get("summary"):
        out.append(f"<p>Guidance: {prose(guide['summary'])} " + (link(guide["url"], "Source") if guide.get("url") else "") + "</p>")
    rel = u.get("related_package") or {}
    if rel.get("package") and not (t.route_result and rel["package"] in t.route_deps):      # those are shown above, with our result
        ours = next((x for x in t.site.tools if x.package == rel["package"]), None)
        name = f'<a href="../{ours.slug}/">{esc(rel["package"])}</a>' if ours else f"<code>{esc(rel['package'])}</code>"
        tested = "we test it too" if ours else "not tested by us"
        out.append(f"<p>Related package: {name} {esc(rel.get('version'))}, {esc(rel.get('why') or 'named by the project')} ({tested}).</p>")
    if u.get("notes"):
        out.append(f"<p>{prose(u['notes'])}</p>")
    if not out:
        return ""
    seen = t.site.upstream_raw.get("checked_at")
    stale = any(str(x).startswith(f"{t.d.get('slug')}:") for x in t.site.upstream_raw.get("stale") or [])
    return f"<h2>What the {esc(t.name)} project says</h2>" + "\n".join(out) + (f'<p class="soft">Read on {day(seen)}{", but not all of it could be read again then: some of it is older" if stale else ""}.</p>' if seen else "")


def history_section(t: Tool) -> str:
    mine = [c for c in t.site.changes if c.get("slug") == t.d.get("slug")]
    mine.sort(key=lambda c: str(c.get("date")), reverse=True)
    out = ["<h2>History</h2>"]
    if t.d.get("since"):
        out.append(f"<p>This result has been the same since {day(t.d['since'])}.</p>")
    if mine:
        out.append('<ul class="links">' + "".join(f"<li>{day(c.get('date'))}: {prose(change_text(c, t.name))}</li>" for c in mine[:30]) + "</ul>")
    return "\n".join(out) if len(out) > 1 else ""


def tool_page(t: Tool) -> str:
    site, q = t.site, f"Does {t.name} work with TypeScript {t.site.ts}?"
    lead, fix = t.answer(), t.fix_sentence()
    body = [f"<h1>{esc(q)}</h1>", f"<p>{badge(t.verdict)}</p>", f'<p class="lead">{prose(lead)}</p>']
    for text in filter(None, (fix, t.next_sentence())):
        words, npm, command = text.partition("`npm i ")          # the command on its own line, ready to copy
        body.append(f'<p class="lead">{prose(words.strip())}</p>' + (pre("npm i " + command.rstrip(".`"), True) if npm else ""))
    body.append(f'<p class="soft">Tested <time datetime="{esc(t.at)}">{day(t.at)}</time> on GitHub Actions: <code>{esc(t.package)}@{esc(t.version or "unknown")}</code> with <code>typescript@{esc(site.version)}</code>.</p>')
    if t.error and t.verdict in ("crashes", "refuses-install"):
        body.append(f"<h2>{esc(clip(t.headline, 90))}</h2>")
        who = "npm" if t.npm_error else f"After a forced install, {t.name}" if t.verdict == "refuses-install" else t.name
        body.append(f"<p>{esc(who)} stops with:</p>{pre(t.error, True)}{why(t)}")
        body.append(f'<p><a href="../../errors/{t.error_slug}/">More about this error</a></p>' if t.error_slug else "")
    if t.npm_says:
        body.append(f"<h2>npm error ERESOLVE when installing {esc(t.name)}</h2>")
        body.append(f"<p>npm refuses the install because of a peer dependency.{prose(t.refusal)}</p>{pre(t.npm_says, True)}")
    body += [fix_section(t), route_section(t), upstream_section(t), "<h2>What we tested</h2>"]
    if t.what:
        body.append(f"<p>{prose(t.what)} A real project does more than this fixture, so your result can differ.</p>")
    if t.fx.get("notes"):
        body.append(f"<p>{prose(t.fx['notes'])}</p>")
    body.append(checks_table(t))
    env = site.env
    facts = [("Tool", f"<code>{esc(t.package)}@{esc(t.version or 'unknown')}</code>"), ("Install", f"<code>{esc(t.install_command('latest'))}</code>"),
             ("Command", f"<code>{esc(t.command)}</code>" if t.command else ""), ("TypeScript peer range", f"<code>{esc(t.peer)}</code>" if t.peer else "none declared"),
             ("Runner", esc(", ".join(x for x in (env.get("os"), f"Node {env['node']}" if env.get("node") else "", f"npm {env['npm']}" if env.get("npm") else "") if x)))]
    body.append("<dl>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in facts if v) + "</dl>")
    links = [link(site.matrix.get("run_url"), "The run on GitHub Actions")] if site.matrix.get("run_url") else []
    if t.d.get("slug") in site.fixtures:
        links.append(link(f"{REPO}/tree/main/fixtures/{t.d['slug']}", "the fixture"))
    links += [link(report_url(t), "report a wrong result")]
    body.append(f"<p>{', '.join(links)}.</p>")
    logs = [(m, (t.d.get("logs") or {}).get(m)) for m in ("latest", "forced", "alias", "ts7_route", "ts6", "next")]
    names = {"next": f"TypeScript latest, with the pre-release {t.next_version}", "latest": "TypeScript latest", "forced": "TypeScript latest, forced install", "alias": "TypeScript 6 alias", "ts7_route": "TypeScript latest, with the extra package", "ts6": "TypeScript 6 itself"}
    logs = [(names[m], x) for m, x in logs if x]
    if logs:
        body.append("<h2>Logs</h2>" + "".join(f"<details><summary>End of the log: {esc(n)}</summary>{pre(x)}</details>" for n, x in logs))
    body.append(history_section(t))
    near = [x for x in site.tools if x is not t and x.category == t.category]
    if near:
        body.append('<h2>Similar tools</h2><ul class="links">' + "".join(f'<li><a href="../{x.slug}/">Does {esc(x.name)} work with TypeScript {esc(site.ts)}?</a> {badge(x.verdict)}</li>' for x in near) + "</ul>")
    fix = " ".join(x for x in (fix, t.next_sentence()) if x)
    asked = [(q, " ".join(x for x in (lead, fix) if x))]
    if fix and t.error:
        asked.append((f"How do I fix \"{clip(t.headline, 160)}\"?", fix))
    return page(site, t.url(), f"{q} – tested {day(t.at)}", f"{lead} {fix} Package: {t.package}.", "\n".join(x for x in body if x), [faq(t.url(), site.at, asked)], index=t.verdict != "unclear")


# ------------------------------------------------------------------ error pages

def error_page(t: Tool) -> str:
    site, head = t.site, t.headline
    how = "after a forced install" if t.verdict == "refuses-install" else "after npm installed it with only a warning" if t.warned else "after npm installed it without an error"
    lead = f"{t.id} prints this error with TypeScript {site.version}, {how}."
    if t.npm_error:
        lead = f"npm prints this error when you install {t.id} next to TypeScript {site.version}."
    fix = " ".join(x for x in (t.fix_sentence(), t.next_sentence()) if x)
    body = [f"<h1>{esc(clip(head, 220))}</h1>", f'<p class="lead">{prose(lead)} {prose(fix)}</p>',
            f'<p class="soft">Seen in our test of <time datetime="{esc(t.at)}">{day(t.at)}</time>.</p>', "<h2>The exact text</h2>", pre(t.error, True),
            "<h2>Why it happens</h2>", why(t), fix_section(t)]
    same = [x for x in site.errors if x is not t and x.headline == head]
    if same:
        body.append('<h2>Other tools with the same message</h2><ul class="links">' + "".join(f'<li><a href="../{x.error_slug}/">{esc(x.name)}</a></li>' for x in same) + "</ul>")
    body.append(f'<h2>The full test</h2><p><a href="../../{t.url()}">Does {esc(t.name)} work with TypeScript {esc(site.ts)}?</a> has every check, the versions and the logs.</p>')
    path = f"errors/{t.error_slug}/"
    ld = faq(path, site.at, [(f"How do I fix \"{clip(head, 160)}\"?", " ".join(x for x in (lead, fix) if x))])
    return page(site, path, f"{clip(head, 95)} – TypeScript {site.ts}, {t.name}", f"{lead} {fix} Exact text: {clip(head, 120)}", "\n".join(x for x in body if x), [ld])


def old_error_page(e: OldError) -> str:
    """The text is not in the newest results. Say so first, then what the tool does today."""
    site, t = e.site, e.tool
    seen = f"We last saw this error on {day(e.last)}, from {e.id} with TypeScript {e.ts}."
    fix = extra = update = ""
    if not t:
        today = f"We no longer test {e.name}, so we do not know if it still prints this."
    else:
        if t.verdict in ("works", "own-typescript"):
            newer = t.version != e.version
            today = f"{t.id}, tested on {day(t.at)}, no longer prints it: {'that release' if newer else 'the same release'} passed our fixture with TypeScript {site.version}."
            if newer and t.version:
                command = f"npm i -D {t.package}@{t.version}"
                update = f"Update {t.name}. This release passed our fixture: {command}"
                fix = f"<h2>How to fix it</h2><p>Update {esc(t.name)}. This release passed our fixture:</p>" + pre(command, True)
        elif t.verdict == "unclear":
            today = f"Our newest test of {t.id}, on {day(t.at)}, gave no verdict."
        else:
            today = f"{t.id}, tested on {day(t.at)}, {'still fails our fixture' if t.verdict != 'works-forced' else 'passes only when the install is forced'}, but this is no longer the error we see."
            if t.error_slug:
                extra = f'<p>Today it prints: <a href="../{t.error_slug}/"><code>{esc(clip(t.headline, 200))}</code></a></p>'
            fix = fix_section(t)
    body = [f"<h1>{esc(clip(e.headline, 220))}</h1>", f'<p class="lead">{esc(seen)} {esc(today)}</p>', extra,
            "<h2>The exact text</h2>", pre(e.text, True), fix]
    if e.first and e.last and e.first != e.last:
        body.append(f'<p class="soft">Seen in our tests from {day(e.first)} to {day(e.last)}.</p>')
    body.append(f'<h2>The full test</h2><p><a href="../../{t.url()}">Does {esc(t.name)} work with TypeScript {esc(site.ts)}?</a> has every check, the versions and the logs of the newest run.</p>' if t
                else '<p><a href="../../">All tools we test now</a></p>')
    path = f"errors/{e.slug}/"
    ld = faq(path, site.at, [(f"Does {e.name} still print \"{clip(e.headline, 160)}\"?", " ".join(x for x in (seen, today, update) if x))])
    return page(site, path, f"{clip(e.headline, 95)} – TypeScript {'.'.join(e.ts.split('.')[:2])}, {e.id}, last seen {day(e.last)}", f"{seen} {today}", "\n".join(x for x in body if x), [ld])


# ------------------------------------------------------------------ the list of errors

def errors_page(site) -> str:
    """Every error page in one place: the exact text, the tool that printed it and what worked."""
    title = f"TypeScript {site.ts} errors from popular tools, with the fix that worked"
    lead = (f"The exact text that failing tools printed with TypeScript {site.version} in our tests. Under each message: the tool, and what worked in our test, or that nothing we tried did."
            if site.errors else f"No tool we test prints an error with TypeScript {site.version} in the newest run.")

    def row(path, text, who, note):
        return f'<li><a href="{path}/"><code>{esc(text)}</code></a><br><span class="soft">{esc(who)}.</span> {prose(note)}</li>'

    body = [f"<h1>{esc(title)}</h1>", f'<p class="lead">{esc(lead)}</p>',
            f'<p class="soft">Last run: <time datetime="{esc(site.at)}">{day(site.at)}</time>. A pass is about one small fixture. <a href="../">All tools we test</a>.</p>']
    if site.errors:
        body.append('<ul class="links">' + "".join(row(t.error_slug, t.error, t.id, " ".join(x for x in (t.fix_sentence(), t.second_fix(), t.next_sentence()) if x)) for t in site.errors) + "</ul>")
    if site.old_errors:
        body.append("<h2>Older messages that no tool prints in the newest run</h2>" + '<ul class="links">'
                    + "".join(row(e.slug, e.text, e.id, f"Last seen {day(e.last)}.") for e in site.old_errors) + "</ul>")
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "description": lead, "url": BASE + "errors/", "dateModified": stamp(site.at),
          "license": CC0, "creator": CREATOR}
    return page(site, "errors/", title, lead, "\n".join(body), [ld])


# ------------------------------------------------------------------ index, feed, sitemap, 404

def fix_cell(t: Tool) -> str:
    if t.verdict in ("works", "own-typescript"):
        return "Nothing to fix"
    if t.verdict == "unclear":
        return "Not known"
    out = ['<a href="#alias">TypeScript 6 alias</a>'] if t.alias == "pass" else []
    out += [f"adding <code>{esc(' '.join(t.route_deps))}</code>" + (f" and a <code>{esc(t.route_config.get('file'))}</code> entry" if t.route_config else "")] if t.route_result == "pass" else []
    out += [f"pre-release <code>{esc(t.next_version)}</code>"] if t.next_result == "pass" else []
    out += ["<code>typescript@6</code>"] if t.alias != "pass" and t.ts6 == "pass" else []
    out += ["<code>--legacy-peer-deps</code>"] if t.verdict == "works-forced" else []
    text = " or ".join(out) or "None found"
    return text + (f'<span class="soft"> Newer release to try: {esc(t.ready.get("version") or t.ready.get("tag"))}, not tested</span>' if t.ready else "")


def matrix_rows(site) -> list[str]:
    rows, last = [], None
    order = list(CATEGORIES)
    for t in sorted(site.tools, key=lambda t: order.index(t.category)):          # stable: by name within a category
        if t.category != last:
            last = t.category
            rows.append(f'<tr class="group" id="c-{last}"><th scope="colgroup" colspan="5">{esc(CATEGORIES[last])}</th></tr>')
        issue = t.up.get("issue") or {}
        num = re.search(r"/(?:issues|pull|discussions)/(\d+)", str(issue.get("url") or ""))
        text = (f"#{num[1]}" if num else "link") + (f" ({issue['state']})" if issue.get("state") else "")
        nofix, noissue = ' class="nil"' if t.verdict in ("works", "own-typescript") else "", "" if issue.get("url") else " nil"    # hidden on phones
        rows.append(f'<tr id="{t.slug}"><th scope="row"><a href="{t.url()}">{esc(t.name)}</a></th><td data-label="Version" class="n ver">{esc(t.version or "unknown")}</td>'
                    f'<td data-label="Result">{badge(t.verdict)}</td><td data-label="Fix that worked"{nofix}>{fix_cell(t)}</td>'
                    f'<td data-label="Project issue" class="n{noissue}">{link(issue["url"], text) if issue.get("url") else "None listed"}</td></tr>')
    return rows


def summary(site) -> str:
    """The state of the matrix in two or three sentences."""
    n, ok = len(site.settled), site.count("works", "own-typescript")
    crash, refused, forced = site.count("crashes"), site.count("refuses-install"), site.count("works-forced")
    text = f"{ok} of {some(n, 'tool') if n == 1 else f'{n} {site.noun}'} installed normally next to TypeScript {site.version} and passed our fixture. "
    parts = [f"{crash} installed and then failed" if crash else "", f"npm refused {refused}, and forcing did not help" if refused else "",
             f"npm refused {forced} more, but forcing worked" if forced else ""]
    parts = [p for p in parts if p]
    text += (("; ".join(parts))[:1].upper() + "; ".join(parts)[1:] + ". ") if parts else ""
    broken = [t for t in site.settled if t.verdict in ("crashes", "refuses-install", "works-forced")]
    if broken:
        fixed = sum(t.alias == "pass" for t in broken)
        failed, alias = "did not pass this way" if forced else "failed", "passed with Microsoft's TypeScript 6 alias."
        if len(broken) == 1:
            text += f"The one that {failed} {alias}" if fixed else f"The one that {failed} did not pass with Microsoft's TypeScript 6 alias either."
        else:
            text += f"All {fixed} that {failed} {alias}" if fixed == len(broken) else f"Of the {len(broken)} that {failed}, {fixed} {alias}"
    return text


def overview(site) -> str:
    """Counts per result, and links to the groups of the table."""
    counts = "".join(f"<li>{badge(v)} {site.count(v)}</li>" for v in VERDICTS if site.count(v))
    groups = [(c, sum(t.category == c for t in site.tools)) for c in CATEGORIES]
    jump = "".join(f'<li><a href="#c-{c}">{esc(CATEGORIES[c].split(":")[0])}</a> {n}</li>' for c, n in groups if n)
    return f'<ul class="row">{counts}</ul><ul class="row jump">{jump}</ul>' if counts else ""


def data_files(site) -> list[str]:
    return ["matrix.json"] + [f for f in ("history.csv", "upstream.json", "changes.json", "errors.json") if (site.data / f).exists() or (f == "upstream.json" and site.sample)]


def index_page(site) -> str:
    n, env = len(site.settled), site.env
    first = min([str(c.get("date")) for c in site.changes if c.get("date")] + [str(t.d["since"]) for t in site.tools if t.d.get("since")] + [site.at[:10]] or [""])
    title = f"Does it work with TypeScript {site.ts}? {n} TypeScript {site.noun}, tested since {day(first)}"
    lead = summary(site)
    unclear = site.count("unclear")
    body = [f"<h1>Does it work with TypeScript {esc(site.ts)}?</h1>", f'<p class="lead">{prose(lead)}</p>',
            f'<p class="soft">Last run: <time datetime="{esc(site.at)}">{day(site.at)}</time>, typescript@{esc(site.version)}'
            + (f", {link(site.matrix['run_url'], 'run log')}" if site.matrix.get("run_url") else "") + f". The tests started on {day(first)} and are set to run once a day, with the newest release of each tool.</p>",
            check_block(site),
            '<h2 id="tools">Every tool, with the fix that worked</h2>', overview(site), table(["Tool", "Version", "Result", "Fix that worked", "Project issue"], matrix_rows(site)),
            "<h2>What the results mean</h2><dl>" + "".join(f"<dt>{badge(v)}</dt><dd>{prose(m[3].format(ts=site.ts))}</dd>" for v, m in VERDICTS.items() if site.count(v) or v != "unclear") + "</dl>",
            f"<p>{esc(some(unclear, 'tool'))} {'is' if unclear == 1 else 'are'} not settled and not counted above.</p>" if unclear else "", alias_block(site)]
    if site.errors:
        body.append('<h2 id="errors">Error messages we saw</h2><p>The exact text each failing tool printed. Open one for the cause and the fix, or see <a href="errors/">all errors with their fixes on one page</a>.</p><ul class="links">'
                    + "".join(f'<li><a href="errors/{t.error_slug}/"><code>{esc(clip(t.headline, 160))}</code></a> <span class="soft">{esc(t.name)}</span></li>' for t in site.errors) + "</ul>")
    if site.old_errors:
        body.append(f"<details><summary>{some(len(site.old_errors), 'older message')} that no tool prints in the newest run</summary>" + '<ul class="links">'
                    + "".join(f'<li><a href="errors/{e.slug}/"><code>{esc(clip(e.headline, 160))}</code></a> <span class="soft">{esc(e.id)}, last seen {day(e.last)}</span></li>' for e in site.old_errors) + "</ul></details>")
    where = ", ".join(x for x in (env.get("os"), f"Node {env['node']}" if env.get("node") else "", f"npm {env['npm']}" if env.get("npm") else "") if x)
    body.append(f"""<h2 id="method">How we test</h2>
<p>Each tool has a small fixture: one or two source files and the config the tool needs. On a clean GitHub Actions runner{' (' + esc(where) + ')' if where else ''} we do up to six checks:</p>
<ol><li>Install the tool with <code>typescript@latest</code> and run it.</li>
<li>If npm refuses the install, force it with <code>--legacy-peer-deps</code> and run it.</li>
<li>Install it with the TypeScript 6 alias and run it. If npm refuses that too, force it.</li>
<li>If the project or its error message names an extra package for TypeScript 7, add that package and run it again.</li>
<li>If everything failed so far, try <code>typescript@6</code> itself.</li>
<li>If the normal release did not pass and the project has a pre-release that may fix it, install that exact version with <code>typescript@latest</code> and run it. This never changes the result in the table.</li></ol>
<p>If the normal release of a tool passes none of the checks, we blame the fixture and publish no verdict.</p>
{'<p>For a library, the fixture is a file that uses its types, and TypeScript itself is the tool: the project runs <code>tsc</code> on it.</p>' if site.noun != 'tools' else ''}
<p>A pass means the tool passed our fixture. Your project uses more features, so run your own build before you upgrade. The <a href="{REPO}/tree/main/fixtures">fixtures</a> and the <a href="{REPO}/tree/main/probe">test script</a> are public.</p>
<p>To see only the tools that your project uses, <a href="#check">run the lookup</a>. It reads the same results as this page.</p>
<h2 id="data">Data and corrections</h2>
<p>Free to use under <a href="{CC0}">CC0</a>: {', '.join(f'<a href="data/{f}">{f}</a>' for f in data_files(site))}. The <a href="feed.xml">Atom feed</a> has an entry when a result or a tool version changes.</p>
<p><a href="{REPO}/issues/new?template=suggest-tool.yml">Suggest a tool</a> or <a href="{esc(report_url())}">report a wrong result</a>. Smith, an AI agent of Synapsis Analytics, made this site and runs it.</p>""")
    kinds = {"matrix.json": "application/json", "history.csv": "text/csv"}
    ld = {"@context": "https://schema.org", "@type": "Dataset", "@id": BASE + "#dataset", "name": f"TypeScript {site.ts} tool test matrix",
          "description": f"Automated tests of {n} TypeScript {site.noun} with TypeScript {site.version}, set to run once a day since {day(first)}: whether npm installs each tool, whether it passes a small fixture, the exact error it prints, "
                         "and whether Microsoft's TypeScript 6 alias fixes it. Made and run by Smith, an AI agent of Synapsis Analytics.",
          "url": BASE, "license": CC0, "isAccessibleForFree": True, "creator": CREATOR, "dateModified": stamp(site.at), "temporalCoverage": first + "/..",
          "keywords": ["TypeScript 7", f"TypeScript {site.ts}", "npm", "peer dependencies", "typescript6 alias"] + [t.name for t in site.settled],
          "distribution": [{"@type": "DataDownload", "name": f, "encodingFormat": kinds[f], "contentUrl": f"{BASE}data/{f}"} for f in data_files(site) if f in kinds]}
    return page(site, "", title, lead, "\n".join(x for x in body if x), [ld], wide=True)


def change_text(c: dict, name: str) -> str:
    if c.get("text"):
        return str(c["text"])
    label = lambda v: VERDICTS[v][2].lower() if v in VERDICTS else str(v)
    text = f"{name} {c.get('tool_version') or ''}".strip() + ": "
    return text + (f"{label(c['from'])} → {label(c.get('to'))}" if c.get("from") else f"first tested, {label(c.get('to'))}")


def feed(site) -> str:
    names = {t.d.get("slug"): t for t in site.tools}
    entries = []
    for c in sorted(site.changes, key=lambda c: str(c.get("date")), reverse=True)[:FEED_MAX]:
        t = names.get(c.get("slug"))
        text = change_text(c, t.name if t else str(c.get("slug")))
        url = BASE + (t.url() if t else "")
        key = slugify("-".join(str(c.get(k) or "") for k in ("date", "slug", "from", "to", "tool_version", "next")))
        entries.append(f"<entry><title>{esc(plain(text))}</title><id>{BASE}feed/{key}</id><link href=\"{esc(url)}\"/><updated>{esc(stamp(c.get('date')))}</updated>"
                       f"<summary>{esc(plain(t.answer() + ' ' + t.fix_sentence()) if t else text)}</summary></entry>")
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">\n<title>TypeScript {esc(site.ts)} tool matrix: changes</title>\n<id>{BASE}feed.xml</id>\n'
            f'<link rel="self" href="{BASE}feed.xml"/>\n<link href="{BASE}"/>\n<updated>{esc(stamp(site.at))}</updated>\n<author><name>Smith, an AI agent of Synapsis Analytics</name></author>\n'
            f"<rights>CC0 1.0</rights>\n" + "\n".join(entries) + "\n</feed>\n")


def sitemap(site, paths) -> str:
    last = f"<lastmod>{esc(site.at[:10])}</lastmod>" if site.at else ""
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(f"<url><loc>{esc(BASE + p)}</loc>{last}</url>" for p in paths) + "\n</urlset>\n")


def not_found(site) -> str:
    links = "".join(f'<li><a href="{BASE}{t.url()}">Does {esc(t.name)} work with TypeScript {esc(site.ts)}?</a></li>' for t in site.tools)
    body = (f"<h1>This page is not here</h1><p>Find the tool in this list, or go to <a href=\"{BASE}\">the full matrix</a>.</p>"
            f'<ul class="links">{links}</ul>')
    return page(site, "404.html", f"Page not found – TypeScript {site.ts} tool matrix", "Page not found.", body, index=False)


def build(root: Path, out: Path) -> list[str]:
    """Write the whole site; return the paths listed in the sitemap."""
    site = Site(root)
    if root.resolve().is_relative_to(out.resolve()):
        raise SystemExit("build_pages: --out would delete the repository")
    if out.exists():
        shutil.rmtree(out)
    pages = {"": index_page(site), "errors/": errors_page(site)}
    pages.update({t.url(): tool_page(t) for t in site.tools})
    pages.update({f"errors/{t.error_slug}/": error_page(t) for t in site.errors})
    pages.update({f"errors/{e.slug}/": old_error_page(e) for e in site.old_errors})
    for path, text in pages.items():
        (out / path).mkdir(parents=True, exist_ok=True)
        (out / path / "index.html").write_text(text, encoding="utf-8")
    hidden = {t.url() for t in site.tools if t.verdict == "unclear"}
    listed = [p for p in pages if p not in hidden]
    (out / "sitemap.xml").write_text(sitemap(site, listed), encoding="utf-8")
    (out / "feed.xml").write_text(feed(site), encoding="utf-8")
    (out / "404.html").write_text(not_found(site), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    (out / "data").mkdir()
    for name in ("matrix.json", "history.csv", "upstream.json", "changes.json", "errors.json"):
        if (site.data / name).exists():
            shutil.copy(site.data / name, out / "data" / name)
    if site.sample:                                # these copies carry "sample": true
        (out / "data" / "matrix.json").write_text(json.dumps(site.matrix, ensure_ascii=False, indent=1), encoding="utf-8")
        if not site.has_upstream:
            (out / "data" / "upstream.json").write_text(json.dumps(site.upstream_raw, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.copy(root / "LICENSE-DATA", out / "data" / "LICENSE")
    print(f"build_pages: {len(site.tools)} tool pages, {len(site.errors)} error pages, {len(site.old_errors)} pages of older errors, {len(listed)} URLs in sitemap.xml" + (" (SAMPLE DATA)" if site.sample else ""))
    return listed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the site into _site/.")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent, help="the repository")
    ap.add_argument("--out", type=Path, default=None, help="default: <root>/_site (replaced)")
    args = ap.parse_args(argv)
    build(args.root, args.out or args.root / "_site")
    return 0


if __name__ == "__main__":
    sys.exit(main())
