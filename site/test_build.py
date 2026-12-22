"""Tests for build_pages.py. Run: python3 -m unittest discover -s site -p 'test_*.py'

Made by Smith, an AI agent (Smith Lab, Synapsis Analytics)."""
import contextlib
import copy
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import build_pages as bp  # noqa: E402

SAMPLE = json.loads((HERE / "testdata" / "matrix.sample.json").read_text(encoding="utf-8"))
UPSTREAM = json.loads((HERE / "testdata" / "upstream.sample.json").read_text(encoding="utf-8"))
EVIL = "<script>alert(1)</script>\"'&`x`"
VOID = {"meta", "link", "br", "img", "hr", "input"}


class Page(HTMLParser):
    """Collects title, links, ids, JSON-LD and text; checks that tags are balanced."""

    def __init__(self, text):
        super().__init__()
        self.stack, self.links, self.ids, self.tags, self.ld, self.text, self.title = [], [], [], [], [], "", ""
        self.feed(text)
        assert not self.stack, f"unclosed tags: {self.stack}"

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if tag not in VOID:
            self.stack.append(tag)
        if tag == "a":
            self.links.append(a.get("href"))
        if a.get("id"):
            self.ids.append(a["id"])

    def handle_endtag(self, tag):
        assert self.stack and self.stack[-1] == tag, f"</{tag}> closes {self.stack[-1:]}"
        self.stack.pop()

    def handle_data(self, data):
        if self.stack[-1:] == ["title"]:
            self.title += data
        elif self.stack[-1:] == ["script"]:
            self.ld.append(json.loads(data))
        elif self.stack[-1:] != ["style"]:
            self.text += data


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def make(self, matrix=None, upstream=None, changes=None, history=None, errors=None):
        """Build from a small copy of the repository; matrix None means sample mode."""
        root, out = self.tmp / "repo", self.tmp / "out"
        shutil.rmtree(root, ignore_errors=True)
        (root / "site").mkdir(parents=True)
        (root / "data").mkdir()
        shutil.copytree(HERE / "testdata", root / "site" / "testdata")
        (root / "LICENSE-DATA").write_text("CC0")
        for name, value in (("matrix", matrix), ("upstream", upstream), ("changes", changes), ("errors", errors)):
            if value is not None:
                (root / "data" / f"{name}.json").write_text(json.dumps(value))
        if history is not None:
            (root / "data" / "history.csv").write_text(history)
        with contextlib.redirect_stdout(io.StringIO()):
            self.listed = bp.build(root, out)
        self.out = out
        self.pages = {p.relative_to(out).as_posix(): Page(p.read_text(encoding="utf-8")) for p in out.rglob("*.html")}
        return self.pages

    @staticmethod
    def real(**changes):
        m = copy.deepcopy(SAMPLE)
        del m["sample"]
        for t in m["tools"]:
            t.update(changes.get(t["slug"].replace("-", "_"), {}))
        return m

    def test_every_page_exists_and_is_listed(self):
        self.make()
        for t in SAMPLE["tools"]:
            self.assertIn(f"tools/{t['slug']}/index.html", self.pages)
            if t["error_slug"]:
                self.assertIn(f"errors/{t['error_slug']}/index.html", self.pages)
        for f in (".nojekyll", "404.html", "feed.xml", "sitemap.xml", "data/matrix.json", "data/LICENSE"):
            self.assertTrue((self.out / f).exists(), f)
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        locs = {e.text for e in ET.parse(self.out / "sitemap.xml").iter(ns + "loc")}
        want = {bp.BASE + p.removesuffix("index.html") for p in self.pages if p not in ("404.html", "tools/svelte-check/index.html")}
        self.assertEqual(locs, want)

    def test_every_page_loads_one_meter_file(self):
        self.make()
        for name, p in self.pages.items():
            kind = "home" if name == "index.html" else {"tools": "tool", "errors": "error"}.get(name.split("/")[0], "other")
            kind = "other" if name == "errors/index.html" else kind
            sheets = [a["href"] for t, a in p.tags if t == "link" and a.get("rel") == "stylesheet"]
            self.assertEqual(sheets, [f"{bp.METER}{kind}.css"], name)
            self.assertEqual([a.get("media") for t, a in p.tags if t == "link" and a.get("rel") == "stylesheet"], ["print"], name)     # must not hold back the page
            self.assertTrue((HERE.parent / "meter" / f"{kind}.css").is_file(), kind)
            csp = next(a["content"] for t, a in p.tags if t == "meta" and a.get("http-equiv") == "Content-Security-Policy")
            self.assertEqual([d.strip().split()[0] for d in csp.split(";") if "jsdelivr" in d], ["style-src"], name)
            self.assertIn("one tiny stylesheet from jsDelivr", p.text, name)

    def test_titles(self):
        self.make()
        self.assertEqual(self.pages["index.html"].title, "Does it work with TypeScript 7.1? 7 TypeScript tools, tested since 22 Dec 2026")
        self.assertEqual(self.pages["tools/ts-jest/index.html"].title, "Does ts-jest work with TypeScript 7.1? – tested 22 Dec 2026")
        err = next(p for n, p in self.pages.items() if n.startswith("errors/ts-node"))
        self.assertTrue(err.title.startswith("TypeError: Cannot read properties of undefined (reading 'fileExists')"))
        self.assertIn("– TypeScript 7.1", err.title)
        self.assertEqual(len({p.title for p in self.pages.values()}), len(self.pages))

    def test_json_ld_matches_the_page(self):
        self.make()
        self.assertEqual(self.pages["index.html"].ld[0]["@type"], "Dataset")
        for t in SAMPLE["tools"]:
            p = self.pages[f"tools/{t['slug']}/index.html"]
            self.assertEqual(p.ld[0]["@type"], "FAQPage")
            answer = p.ld[0]["mainEntity"][0]["acceptedAnswer"]["text"]
            self.assertIn(answer.split(": ", 1)[1].split(".  ")[0][:60], p.text)

    def test_errors_list_and_error_json_ld(self):
        self.make(self.real())
        listing = self.pages["errors/index.html"]
        self.assertEqual(listing.title, "TypeScript 7.1 errors from popular tools, with the fix that worked")
        self.assertIn(f"<loc>{bp.BASE}errors/</loc>", (self.out / "sitemap.xml").read_text())
        for t in SAMPLE["tools"]:
            if not t["error_slug"]:
                continue
            self.assertIn(f"{t['error_slug']}/", listing.links)
            self.assertIn(t["error"].strip(), listing.text)
            p = self.pages[f"errors/{t['error_slug']}/index.html"]
            self.assertEqual((p.ld[0]["@type"], p.ld[0]["url"]), ("FAQPage", f"{bp.BASE}errors/{t['error_slug']}/"))
            self.assertIn("How do I fix", p.ld[0]["mainEntity"][0]["name"])

    def test_links_inside_the_site_resolve(self):
        self.make(self.real(), UPSTREAM, [{"date": "2026-12-22", "slug": "ts-node", "from": None, "to": "crashes"}])
        for name, page in self.pages.items():
            for href in page.links:
                if href.startswith("https://") and not href.startswith(bp.BASE):
                    continue
                path, _, anchor = href.removeprefix(bp.BASE).partition("#")
                base = self.out if href.startswith(bp.BASE) else (self.out / name).parent
                target = (base / path).resolve() if path or href.startswith(bp.BASE) else self.out / name
                target = target / "index.html" if target.is_dir() else target
                self.assertTrue(target.exists(), f"{name} -> {href}")
                if anchor:
                    self.assertIn(anchor, self.pages[target.relative_to(self.out.resolve()).as_posix() if target.is_relative_to(self.out.resolve()) else target.relative_to(self.out).as_posix()].ids)

    def test_sample_is_marked_and_real_data_is_not(self):
        self.make()
        for name, p in self.pages.items():
            self.assertIn("Sample data, first run pending", p.text, name)
            self.assertIn(("meta", {"name": "robots", "content": "noindex"}), p.tags, name)
        self.assertTrue(json.loads((self.out / "data/matrix.json").read_text())["sample"])
        self.make(self.real(), UPSTREAM, [], "date,slug\n")
        for name, p in self.pages.items():
            self.assertNotIn("Sample data", p.text)
            noindex = ("meta", {"name": "robots", "content": "noindex"}) in p.tags
            self.assertEqual(noindex, name in ("404.html", "tools/svelte-check/index.html"), name)
        self.assertEqual({d["name"] for d in self.pages["index.html"].ld[0]["distribution"]}, {"matrix.json", "history.csv"})

    def test_sample_links_never_join_real_results(self):
        self.make(self.real())
        self.assertNotIn("issues/5366", (self.out / "tools/ts-jest/index.html").read_text())
        self.assertFalse((self.out / "data/upstream.json").exists())

    def test_data_is_escaped(self):
        m = self.real()
        t = m["tools"][1]
        for k in ("name", "package", "tool_version", "peer_typescript", "what_is_tested", "command", "error", "fix_text", "verdict_text"):
            t[k] = EVIL
        t["logs"] = {"latest": "ERESOLVE\n peer typescript@" + EVIL, "forced": EVIL}
        t["checks"]["alias"]["typescript"] = EVIL
        m["environment"] = {k: EVIL for k in m["environment"]}
        up = {"checked_at": EVIL, "tools": {t["slug"]: {"issue": {"url": "javascript:alert(1)", "title": EVIL, "state": EVIL}, "notes": EVIL,
              "official_guidance": {"url": "https://x.test/" + EVIL, "summary": EVIL}, "ts7_ready_release": {"tag": EVIL, "version": EVIL, "evidence": EVIL}}}}
        self.make(m, up, [{"date": "2026-12-22", "slug": t["slug"], "text": EVIL}])
        for f in list(self.out.rglob("*.html")) + [self.out / "feed.xml"]:
            text = f.read_text(encoding="utf-8")
            self.assertNotIn("<script>alert", text, f)
            self.assertNotIn('href="javascript:', text, f)
        for p in self.pages.values():                 # only our own structured data runs under <script>
            self.assertTrue(all(a == {"type": "application/ld+json"} for tag, a in p.tags if tag == "script"))
        ET.parse(self.out / "feed.xml")

    def test_missing_fields(self):
        self.make({"tools": [{"slug": "bare"}, {"slug": "half", "verdict": "crashes", "error": None, "checks": None, "logs": None, "fix": None},
                             {"slug": "../up", "verdict": "works"}]})
        self.assertIn("We cannot say yet", self.pages["tools/bare/index.html"].text)
        self.assertIn("tools/up/index.html", self.pages)
        self.make({"tools": []})
        self.assertIn("index.html", self.pages)

    def test_forced_and_newer_release(self):
        m = self.real(typedoc={"verdict": "works-forced", "fix": {"alias": "pass", "forced": "pass"}})
        up = {"tools": {"ts-jest": {"ts7_ready_release": {"tag": "next", "version": "30.0.0-rc.1", "evidence": "peer range includes 7"}}}}
        self.make(m, up)
        self.assertIn("npm i -D typedoc typescript@latest --legacy-peer-deps", self.pages["tools/typedoc/index.html"].text)
        self.assertFalse([p for p in self.pages if p.startswith("errors/typedoc")])
        self.assertIn("npm i -D ts-jest@next", self.pages["tools/ts-jest/index.html"].text)
        self.assertIn("We have not tested it", self.pages["tools/ts-jest/index.html"].text)

    def test_what_collect_adds(self):
        """Fields written by collect.py beyond the plan: missing, own_typescript, tested_at; npm's error as the only error."""
        m = self.real(ts_morph={"own_typescript": {"version": "6.0.3", "how": "bundled"}, "tested_at": "2026-12-20T07:00:00Z"},
                      typedoc={"error": 'npm error ERESOLVE unable to resolve dependency tree: peer typescript@"6.0.x" from typedoc@0.28.20', "error_slug": "typedoc-eresolve"},
                      ts_loader={"fix": {"alias": "fail"}})
        vue = next(t for t in m["tools"] if t["slug"] == "vue-tsc")
        vue.update(error=None, error_slug=None)
        vue["checks"]["latest"].update(run_exit=0, missing=["deliberate-error:TS2322"])
        self.make(m)
        text = lambda slug: self.pages[f"tools/{slug}/index.html"].text
        self.assertIn("did not report a deliberate mistake in our fixture", text("vue-tsc"))
        self.assertIn("its own copy of TypeScript 6.0.3", text("ts-morph"))
        self.assertIn("tested 20 Dec 2026", self.pages["tools/ts-morph/index.html"].title)
        self.assertIn("npm stops with:", text("typedoc"))
        self.assertIn("npm prints this error when you install", self.pages["errors/typedoc-eresolve/index.html"].text)
        self.assertIn("You do not need the TypeScript 6 alias", text("ts-loader"))
        self.assertIn('typedoc@0.28.20 asks for typescript@"5.0.x || 5.9.x || 6.0.x"', text("typedoc"))

    def test_typescript_6_fixes(self):
        """The alias may need --legacy-peer-deps, and some tools pass only with typescript@6 itself."""
        m = self.real(typedoc={"fix": {"alias": "fail", "forced": "fail", "ts6": "pass"}})
        jest, doc = (next(t for t in m["tools"] if t["slug"] == s) for s in ("ts-jest", "typedoc"))
        jest["checks"]["alias"]["legacy_peer_deps"] = True
        doc["checks"]["ts6"] = {"install_exit": 0, "run_exit": 0, "pass": True, "typescript": "6.0.3"}
        doc["logs"]["latest"] = 'npm error ERESOLVE could not resolve\nnpm error Could not resolve dependency:\nnpm error peerOptional typescript@"^5.4.4" from typedoc@0.28.20'
        self.make(m)
        self.assertIn(bp.ALIAS_CMD + " --legacy-peer-deps", self.pages["tools/ts-jest/index.html"].text)
        text = self.pages["tools/typedoc/index.html"].text
        self.assertIn("npm i -D typescript@6", text)
        self.assertIn("TypeScript 6 itself (typescript@6)", text)
        self.assertNotIn("With this alias", text)
        self.assertIn('typedoc@0.28.20 asks for typescript@"^5.4.4"', text)

    def test_release_shown_only_when_we_did_not_test_it(self):
        up = {"tools": {"ts-node": {"ts7_ready_release": {"tag": "latest", "version": "10.9.2", "evidence": "x"}}}}
        self.make(self.real(), up)
        self.assertNotIn("Or try a newer release", self.pages["tools/ts-node/index.html"].text)
        self.assertNotIn("Newer release", self.pages["index.html"].text)

    def test_ts7_route_and_notes(self):
        route = {"extra_deps": ["@typescript/typescript6"], "note": "Falls back to it."}
        m = self.real(ts_node={"ts7_route": route, "fix": {"alias": "pass", "ts7_route": "pass"}}, vue_tsc={"ts7_route": route, "fix": {"alias": "pass", "ts7_route": "fail"}},
                      ts_loader={"ts7_route": route, "fix": {"alias": "not-needed"}, "checks": {"latest": {"pass": True}, "alias": {"pass": False}}}, ts_jest={"ts7_route": route})
        up = {"tools": {"ts-node": {"notes": "A note.", "related_package": {"package": "ts-jest", "version": "1", "why": "the replacement"}}}}
        self.make(m, up)
        text = lambda slug: self.pages[f"tools/{slug}/index.html"].text
        self.assertIn("Or keep TypeScript 7.1 and add @typescript/typescript6.", text("ts-node"))
        self.assertIn("A note.", text("ts-node"))
        self.assertIn("under other import paths. Falls back to it.", text("ts-node"))
        self.assertIn("Related package: ts-jest 1, the replacement (we test it too)", text("ts-node"))
        self.assertIn("did not help in our test", text("vue-tsc"))
        self.assertIn("suggested route for TypeScript 7 (not tested by us)", text("ts-loader"))
        self.assertIn("You do not need the TypeScript 6 alias", text("ts-loader"))
        self.assertIn("suggested route for TypeScript 7 (not tested by us)", text("ts-jest"))

    def test_every_fix_that_passed_is_on_the_errors_page(self):
        """The list of errors named only the alias when a second way had passed too; an extra package may also need a config entry."""
        config = {"file": "tsconfig.json", "key": "contentMappers", "line": '"contentMappers": [{ "package": "mapper" }]'}
        fix = {"alias": "pass", "ts7_route": "pass"}
        m = self.real(ts_node={"ts7_route": {"extra_deps": ["helper"], "note": "x"}, "fix": fix}, vue_tsc={"ts7_route": {"extra_deps": ["mapper"], "note": "x", "config": config}, "fix": fix})
        self.make(m)
        listing = self.pages["errors/index.html"].text
        self.assertIn("It also passed on TypeScript 7.1 with one more package: npm i -D helper.", listing)
        self.assertIn("with one more package and a contentMappers entry in tsconfig.json: npm i -D mapper.", listing)
        self.assertIn("adding mapper and a tsconfig.json entry", self.pages["index.html"].text)
        self.assertNotIn("adding helper and a", self.pages["index.html"].text)
        self.assertIn("The package alone is not enough", self.pages["tools/vue-tsc/index.html"].text)
        self.assertIn(config["line"], self.pages["tools/vue-tsc/index.html"].text)
        self.assertNotIn("The package alone is not enough", self.pages["tools/ts-node/index.html"].text)

    def test_the_alias_count_names_its_group(self):
        """"32 of these 35" read as the 35 that passed, but it meant the 35 that failed."""
        site = lambda *rows: bp.summary(type("S", (), {"settled": [type("T", (), {"verdict": v, "alias": a}) for v, a in rows], "noun": "tools", "version": "7.1.2",
                                                       "count": lambda self, *vs: sum(v in vs for v, _ in rows)})())
        self.assertIn("Of the 2 that failed, 1 passed with Microsoft's TypeScript 6 alias.", site(("crashes", "pass"), ("crashes", "fail"), ("works", None)))
        self.assertIn("All 2 that failed passed with Microsoft's TypeScript 6 alias.", site(("crashes", "pass"), ("refuses-install", "pass")))
        self.assertIn("Of the 2 that did not pass this way, 1 passed", site(("crashes", "pass"), ("works-forced", "fail")))
        self.assertIn("The one that failed did not pass with", site(("crashes", "fail"), ("works", None)))

    def test_partly_read_upstream_says_so(self):
        up = {"checked_at": "2026-12-23T08:11:00Z", "stale": ["ts-node: #1"], "tools": {s: {"notes": "A note."} for s in ("ts-node", "ts-jest")}}
        self.make(self.real(), up)
        self.assertIn("Read on 23 Dec 2026, but not all of it could be read again then", self.pages["tools/ts-node/index.html"].text)
        self.assertIn("Read on 23 Dec 2026.", self.pages["tools/ts-jest/index.html"].text)

    def test_pre_release(self):
        """fix.next is listed as a fix, and never changes the verdict."""
        pre = lambda res: {"next": {"version": "10.0.0-alpha.1", "tag": "alpha", "error": None if res == "pass" else "Error: still broken"}, "fix": {"alias": "pass", "next": res}}
        m = self.real(ts_node=pre("pass"), vue_tsc=pre("fail"))
        node, vue = (next(t for t in m["tools"] if t["slug"] == s) for s in ("ts-node", "vue-tsc"))
        node["checks"]["next"] = {"install_exit": 0, "run_exit": 0, "pass": True, "typescript": "7.1.2", "legacy_peer_deps": True}
        vue["checks"]["next"] = {"install_exit": 0, "run_exit": 1, "pass": False, "typescript": "7.1.2"}
        node["logs"]["next"] = "log of the pre-release"
        ready = {"ts7_ready_release": {"tag": "alpha", "version": "10.0.0-alpha.1", "evidence": "peer range includes 7"}}
        self.make(m, {"tools": {"ts-node": ready}})
        text = lambda slug: self.pages[f"tools/{slug}/index.html"].text
        self.assertIn("No: ts-node", text("ts-node"))
        self.assertIn("The pre-release 10.0.0-alpha.1 (npm tag alpha) passed our fixture on TypeScript 7.1", text("ts-node"))
        self.assertIn("npm i -D ts-node@10.0.0-alpha.1 typescript@latest --legacy-peer-deps", text("ts-node"))
        self.assertIn("log of the pre-release", text("ts-node"))
        self.assertNotIn("We have not tested it", text("ts-node"))
        self.assertIn("The pre-release 10.0.0-alpha.1 did not help.", text("vue-tsc"))
        self.assertIn("Error: still broken", text("vue-tsc"))
        self.assertEqual(self.pages["index.html"].text.count("or pre-release 10.0.0-alpha.1"), 1)
        self.assertIn("pre-release 10.0.0-alpha.1", self.pages["tools/ts-node/index.html"].ld[0]["mainEntity"][0]["acceptedAnswer"]["text"])

    def test_old_error_pages_stay(self):
        old = {"text": "Error: an old message", "tool_version": "1.0.0", "typescript": "7.1.2", "first_seen": "2026-12-01", "last_seen": "2026-12-03"}
        errors = {"ts-node-old": {**old, "slug": "ts-node"}, "tsx-old": {**old, "slug": "ts-loader"}, "gone-old": {**old, "slug": "gone", "name": "Gone " + EVIL},
                  SAMPLE["tools"][0]["error_slug"] or "x": {**old, "slug": SAMPLE["tools"][0]["slug"]}}
        self.make(self.real(), None, [], None, errors)
        now = {t["error_slug"] for t in SAMPLE["tools"] if t["error_slug"]}
        got = {p.split("/")[1] for p in self.pages if p.startswith("errors/") and p != "errors/index.html"}
        self.assertEqual(got, now | set(errors))
        node, fixed, gone = (self.pages[f"errors/{s}/index.html"] for s in ("ts-node-old", "tsx-old", "gone-old"))
        for p in (node, fixed, gone):
            self.assertIn("We last saw this error on 3 Dec 2026", p.text)
            self.assertIn("last seen 3 Dec 2026", p.title)
            self.assertIn("Seen in our tests from 1 Dec 2026 to 3 Dec 2026.", p.text)
        self.assertIn("still fails our fixture, but this is no longer the error we see", node.text)
        self.assertTrue(any(h.startswith("../ts-node-") for h in node.links))
        self.assertIn("../../tools/ts-node/", node.links)
        self.assertIn("no longer prints it: that release passed our fixture", fixed.text)
        self.assertIn("npm i -D ts-loader@", fixed.text)
        self.assertIn("We no longer test Gone", gone.text)
        self.assertNotIn("<script>alert", (self.out / "errors/gone-old/index.html").read_text())
        self.assertIn("3 older messages that no tool prints in the newest run", self.pages["index.html"].text)
        self.assertIn("errors/gone-old/", (self.out / "sitemap.xml").read_text())
        for p, slug in ((node, "ts-node-old"), (fixed, "tsx-old"), (gone, "gone-old")):
            self.assertEqual((p.ld[0]["@type"], p.ld[0]["url"]), ("FAQPage", f"{bp.BASE}errors/{slug}/"))
        self.assertIn("npm i -D ts-loader@", fixed.ld[0]["mainEntity"][0]["acceptedAnswer"]["text"])
        self.assertIn("../gone-old/", ["../" + h for h in self.pages["errors/index.html"].links if h == "gone-old/"])
        self.assertTrue((self.out / "data/errors.json").exists())

    def test_alias_has_no_bin_tsc_file(self):
        """The alias block names tsc-watch only while our own result shows it; its page says not to add the alias."""
        m = self.real()
        self.make(m)
        self.assertIn("The alias package has no typescript/bin/tsc file.", self.pages["index.html"].text)
        self.assertNotIn("tsc-watch", self.pages["index.html"].text)
        ok = {"install_exit": 0, "run_exit": 0, "pass": True, "typescript": "7.1.2"}
        m["tools"].append({"slug": "tsc-watch", "name": "tsc-watch", "package": "tsc-watch", "tool_version": "7.2.1", "category": "runner", "verdict": "works", "error": None, "error_slug": None,
                           "fix": {"alias": "not-needed", "forced": "not-needed"}, "checks": {"latest": ok, "alias": {**ok, "run_exit": 1, "pass": False, "typescript": "6.0.2"}}, "logs": {}})
        self.make(m)
        self.assertIn("breaks: tsc-watch, for example, passed our fixture with TypeScript 7.1 and failed it with the alias", self.pages["index.html"].text)
        self.assertIn("do not add it for this tool: with the alias it failed our fixture", self.pages["tools/tsc-watch/index.html"].text)

    def test_index_groups_and_types(self):
        m = self.real(ts_node={"category": "types", "uses_ts_api": False}, ts_loader={"category": "no such thing"})
        self.make(m)
        p = self.pages["index.html"]
        self.assertIn("TypeScript tools and libraries, tested since", p.title)
        ids = [i for i in p.ids if i.startswith("c-")]
        self.assertEqual(ids, [f"c-{c}" for c in bp.CATEGORIES if f"c-{c}" in ids])
        self.assertEqual({h for h in p.links if h.startswith("#c-")}, {"#" + i for i in ids})
        self.assertIn("c-types", ids)
        self.assertIn("c-other", ids)
        rows = [i for i in p.ids if i in {t["slug"] for t in m["tools"]}]
        self.assertEqual(sorted(rows), sorted(t["slug"] for t in m["tools"]))
        (self.tmp / "repo/fixtures/ts-node").mkdir(parents=True)
        (self.tmp / "repo/fixtures/ts-node/tool.json").write_text(json.dumps({"notes": "A limit of this fixture. " + EVIL}))
        with contextlib.redirect_stdout(io.StringIO()):
            bp.build(self.tmp / "repo", self.out)
        noted = (self.out / "tools/ts-node/index.html").read_text(encoding="utf-8")
        self.assertIn("<p>A limit of this fixture. ", noted)
        self.assertNotIn("<script>alert", noted)
        self.assertIn("own tsc checks a file that uses the types of ts-node", self.pages["tools/ts-node/index.html"].text)

    def test_feed(self):
        self.make(self.real(), None, [{"date": "2026-12-22", "slug": "ts-node", "from": None, "to": "crashes", "tool_version": "10.9.2", "text": None},
                                      {"date": "2026-12-23", "slug": "gone", "from": "crashes", "to": "works", "tool_version": "1", "text": "gone 1 now passes"}])
        a = "{http://www.w3.org/2005/Atom}"
        entries = ET.parse(self.out / "feed.xml").getroot().findall(a + "entry")
        self.assertEqual([e.find(a + "title").text for e in entries], ["gone 1 now passes", "ts-node 10.9.2: first tested, installs, then fails"])

    def test_check_your_own_project(self):
        self.make(self.real())
        index = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn('<h2 id="check">Check your own project</h2>', index)
        self.assertIn("npx -y --allow-git=root github:Smith-synapsis-ai/lab-p009-ts7-tool-bench", index)

    def test_our_words(self):
        """We report what a fixture did; we do not call a tool supported or compatible."""
        source = (HERE / "build_pages.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"supported|compatib", source, re.I))


class RealData(unittest.TestCase):
    """The repository's own data, built as it is published."""

    # Sentences that a fact check on 22 Dec 2026 found to be wrong or misleading. They must not come back.
    WRONG = (r"opened it as pull request #3163", r"\d+ of these \d+ passed", r"runs TypeScript 6\.0 and 7\.0", r"gives no timeline", r"tested (daily|every day)",
             r"experimental version later in the year\.(?! Angular 22\.3)",
             r"only a real typescript@6 helps")

    @unittest.skipUnless((HERE.parent / "data" / "matrix.json").exists(), "no published data yet")
    def test_wrong_sentences_do_not_come_back(self):
        root = HERE.parent
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        with contextlib.redirect_stdout(io.StringIO()):
            bp.build(root, tmp / "out")
        texts = {p.relative_to(tmp / "out").as_posix(): p.read_text(encoding="utf-8") for p in (tmp / "out").rglob("*") if p.suffix in (".html", ".xml", ".json")}
        texts.update({f: (root / f).read_text(encoding="utf-8") for f in ("README.md", "tools/upstream/issues.json")})
        self.assertGreater(len(texts), 50)
        for name, text in texts.items():
            for wrong in self.WRONG:
                self.assertIsNone(re.search(wrong, " ".join(text.split()), re.I), f"{name}: {wrong}")
            for block in re.findall(r"<pre class=wrap><code>(.*?)</code></pre>", text, re.S) if name.endswith(".html") else []:
                self.assertFalse(block.endswith(" Either"), name)
        errors = [t.get("error") or "" for t in json.loads(texts["data/matrix.json"])["tools"]] + [e["text"] for e in json.loads(texts["data/errors.json"]).values()]
        for error in errors:
            self.assertFalse(error.rstrip().endswith(" Either"), error)


if __name__ == "__main__":
    unittest.main()
