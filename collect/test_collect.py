"""Run from the repo root: python3 -m unittest discover collect   (standard library only)"""
import csv
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect as c
import readme


def check(passed, exit_=0, eresolve=False, ts="7.1.2", run_exit=None, missing=(), run="", install="", own=None, version="1.0.0"):
    return {"install": {"exit": exit_, "eresolve": eresolve, "peer_warning": False, "log_tail": install},
            "run": {"ran": exit_ == 0, "exit": (0 if passed else 1) if exit_ == 0 and run_exit is None else run_exit,
                    "missing": list(missing), "log_tail": run},
            "pass": passed, "typescript": {"name": "typescript", "version": ts if exit_ == 0 else ""},
            "tool_typescript": own or {}, "tool_version": version if exit_ == 0 else "", "package": "x", "command": "npx x",
            "peer_typescript": "", "node": "v26", "npm": "11", "at": "2026-12-22T08:00:00Z"}


OK, BAD = check(True), check(False, run="TypeError: ts.sys is not a function")
REFUSED = check(False, exit_=1, eresolve=True, install='npm error code ERESOLVE\nnpm error ERESOLVE unable to resolve dependency tree\n'
                'npm error\nnpm error Could not resolve dependency:\nnpm error peer typescript@"<7" from x@1.0.0\n')
ALIAS_OK, ALIAS_BAD = check(True, ts="6.0.2"), check(False, ts="6.0.2")
NESTED = {"resolved": {"path": "x/node_modules/typescript", "version": "6.0.3"}, "nested": [], "bundled": []}


class Verdicts(unittest.TestCase):
    def test_rules(self):
        for want, latest, forced, alias in [
            ("works", OK, None, ALIAS_OK), ("crashes", BAD, None, ALIAS_OK),
            ("works-forced", REFUSED, OK, ALIAS_OK), ("refuses-install", REFUSED, BAD, ALIAS_OK),
            ("unclear", BAD, None, ALIAS_BAD), ("unclear", REFUSED, BAD, ALIAS_BAD),
            ("unclear", None, None, ALIAS_OK), ("unclear", REFUSED, None, ALIAS_OK),
        ]:
            checks = {k: v for k, v in (("latest", latest), ("forced", forced), ("alias", alias)) if v}
            self.assertEqual(c.decide(checks), want)

    def test_tool_that_needs_ts7_is_not_unclear(self):  # ts-loader 10
        checks = {"latest": OK, "alias": ALIAS_BAD}
        self.assertEqual(c.decide(checks), "works")
        e = c.build_entry("x", checks, {"package": "x"}, None, "2026-12-22", set())
        self.assertEqual(e["fix"]["alias"], "not-needed")
        self.assertIn("do not add the alias", e["fix_text"])

    def test_ts7_route_does_not_change_the_verdict(self):
        meta = {"package": "x", "ts7_route": {"extra_deps": ["helper"], "note": "Upstream says so."}}
        e = c.build_entry("x", {"latest": BAD, "alias": ALIAS_OK, "ts7_route": OK}, meta, None, "2026-12-22", set())
        self.assertEqual((e["verdict"], e["fix"]["ts7_route"]), ("crashes", "pass"))
        self.assertIn("npm i -D helper", e["fix_text"])

    def test_alias_fails_but_ts6_passes(self):  # ts-patch rejects the alias package by name
        ts6 = dict(check(True, ts="6.0.3"))
        self.assertEqual(c.decide({"latest": BAD, "alias": ALIAS_BAD, "ts6": ts6}), "crashes")
        self.assertIn("typescript@6", c.fix_text("crashes", "x", {"alias": "fail", "forced": "not-needed"}, "7.1.2", False, ts6))
        self.assertEqual(c.decide({"latest": BAD, "alias": ALIAS_BAD, "ts6": ALIAS_BAD}), "unclear")

    def test_own_typescript(self):
        own = check(True, own=NESTED)
        self.assertEqual(c.decide({"latest": own, "alias": ALIAS_OK}), "own-typescript")
        self.assertEqual(c.decide({"latest": own, "alias": ALIAS_OK}, uses_ts_api=False), "works")
        self.assertEqual(c.decide({"latest": check(False, own=NESTED), "alias": ALIAS_OK}), "crashes")
        root = {"resolved": {"path": "typescript", "version": "7.1.2"}, "nested": [], "bundled": []}
        self.assertIsNone(c.own_typescript(check(True, own=root)))

    def test_eresolve_warning_is_not_a_refusal(self):  # vue-tsc: npm warns, installs, exit 0
        self.assertEqual(c.decide({"latest": check(True, eresolve=True), "alias": ALIAS_OK}), "works")

    def test_missing_output_is_a_crash(self):
        r = check(False, run_exit=0, missing=["dist/index.d.ts"])
        self.assertEqual(c.decide({"latest": r, "alias": ALIAS_OK}), "crashes")


class ErrorLines(unittest.TestCase):
    def test_node_crash(self):
        log = ("/tmp/tmp.AbC12/node_modules/ts-node/dist/configuration.js:91\n    const { a = ts.sys.fileExists } = x;\n        ^\n\n"
               "TypeError: Cannot read properties of undefined (reading 'fileExists')\n    at readConfig (/tmp/tmp.AbC12/x.js:1:2)\n\nNode.js v26.13.1\n")
        self.assertEqual(c.pick_error(log), "TypeError: Cannot read properties of undefined (reading 'fileExists')")

    def test_ansi_and_temp_path(self):
        log = '\x1b[1m\x1b[31mError\x1b[39m\x1b[22m [ERR_PACKAGE_PATH_NOT_EXPORTED]: Package subpath \'./lib/tsc\' is not defined by "exports" in /tmp/tmp.qDL/node_modules/typescript/package.json'
        self.assertEqual(c.pick_error(log), 'Error [ERR_PACKAGE_PATH_NOT_EXPORTED]: Package subpath \'./lib/tsc\' is not defined by "exports" in ./node_modules/typescript/package.json')

    def test_clock_prefix(self):
        self.assertEqual(c.pick_error("07:28:11 [ERROR] [check] x does not currently support TypeScript 7.0."), "[ERROR] [check] x does not currently support TypeScript 7.0.")

    def test_wrapper_lines_are_the_last_choice(self):  # @vercel/ncc
        log = ("Error: Module build failed (from ./node_modules/@vercel/ncc/dist/ncc/loaders/ts-loader.js):\n"
               "TypeError: Cannot read properties of undefined (reading 'fileExists')\n    at findConfigFile (/tmp/tmp.AbC/x.js:1:2)\n")
        self.assertEqual(c.pick_error(log), "TypeError: Cannot read properties of undefined (reading 'fileExists')")
        self.assertEqual(c.pick_error("Error: Module build failed (from ./x.js):\nwebpack compiled with 1 error"), "Error: Module build failed (from ./x.js):")
        self.assertEqual(c.pick_error("Module build failed (from ./x.js): Error: no\nError: later"), "Module build failed (from ./x.js): Error: no")
        self.assertEqual(c.pick_error("error during build:\nBuild failed with 1 error:\nsrc/a.ts error here"), "src/a.ts error here")

    def test_process_id_after_the_clock(self):  # Stryker: a new error page on every run otherwise
        self.assertEqual(c.pick_error("08:36:48 (2249) ERROR Stryker StrykerError: Error: x"), "ERROR Stryker StrykerError: Error: x")

    def test_first_line_wins_and_length(self):
        self.assertEqual(c.pick_error("ok\nError: tool requires the TypeScript compiler API.\nTypeScript 7 does not support it"), "Error: tool requires the TypeScript compiler API.")
        self.assertEqual(len(c.pick_error("Error: " + "x" * 900)), 300)
        self.assertIsNone(c.pick_error("all good\nTests: 1 failed, 1 total"))

    def test_a_sentence_that_goes_on_in_a_list_is_not_cut_in_the_middle(self):
        self.assertEqual(c.pick_error("XError: No file, so TypeScript 7 doesn't check it. Either\n- add this\n- or that"), "XError: No file, so TypeScript 7 doesn't check it.")
        self.assertEqual(c.pick_error("XError: no whole sentence here\n- add this"), "XError: no whole sentence here")
        self.assertEqual(c.pick_error("XError: one. Two is cut\nby the terminal"), "XError: one. Two is cut")
        self.assertEqual(c.pick_error("XError: one. Do this:\n- add this"), "XError: one. Do this:")

    def test_install_summary(self):
        self.assertEqual(c.install_summary(REFUSED["install"]["log_tail"]),
                         'npm error ERESOLVE unable to resolve dependency tree: peer typescript@"<7" from x@1.0.0')

    def test_slug(self):
        e = 'The TypeScript compiler "typescript" (version 7.1.2) does not expose the JavaScript compiler API'
        s = c.error_slug("ts-jest", e)
        self.assertEqual(s, "ts-jest-the-typescript-compiler-typescript-does-not-expose-the")
        self.assertEqual(s, c.error_slug("ts-jest", e.replace("7.1.2", "7.1.3")))
        self.assertEqual(c.error_slug("a", "Error: b c", {"a-b-c"}), "a-b-c-2")
        self.assertEqual(c.error_slug("typescript-eslint", "typescript-eslint does not support TS 7.0."), "typescript-eslint-does-not-support-ts-7-0")
        self.assertEqual(c.error_slug("a", "[!] TypeError: x.y is not a function"), "a-x-y-is-not-a-function")
        self.assertEqual(c.error_slug("a", "[ERROR] [check] no luck"), "a-no-luck")
        self.assertIsNone(c.error_slug("a", None))


class EndToEnd(unittest.TestCase):
    def test_two_runs(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for s in ("x", "y"):
                (t / "fixtures" / s).mkdir(parents=True)
                (t / "fixtures" / s / "tool.json").write_text(json.dumps({"slug": s, "package": s, "uses_ts_api": True, "command": "npx x", "category": "types"}))

            def put(d, slug, **checks):
                for mode, r in checks.items():
                    p = t / d / f"r-{slug}" / slug / mode
                    p.mkdir(parents=True)
                    (p / "result.json").write_text(json.dumps(r))
            put("r1", "x", latest=BAD, alias=ALIAS_OK, next=check(True, version="2.0.0-alpha.1"))
            put("r1", "y", latest=REFUSED, forced=BAD, alias=ALIAS_OK)
            (t / "README.md").write_text(f"{readme.START}\n{readme.END}\n")
            m = c.collect(t / "r1", t / "data", t / "fixtures", "u", "2026-12-22T08:00:00Z", readme_file=t / "README.md")
            self.assertIn("2 tools, last full run 22 Dec 2026", (t / "README.md").read_text())
            self.assertEqual(sorted(json.loads((t / "data" / "errors.json").read_text())), sorted(x["error_slug"] for x in m["tools"]))
            net = check(False, exit_=1, install="npm error code ETIMEDOUT")
            put("r1b", "x", latest=BAD, alias=ALIAS_OK, next=net)           # no network in the pre-release check only
            (t / "data" / "errors.json").unlink()                           # and errors.json starts from the published matrix
            shutil.copytree(t / "data", t / "data2")
            m = c.collect(t / "r1b", t / "data2", t / "fixtures", "u", "2026-12-23T08:00:00Z")
            self.assertEqual((m["tools"][0]["fix"]["next"], m["tools"][0]["next"]["version"], m["tools"][0].get("stale")), ("pass", "2.0.0-alpha.1", None))
            self.assertEqual({e["first_seen"] for e in json.loads((t / "data2" / "errors.json").read_text()).values()}, {"2026-12-22"})
            self.assertEqual(len(json.loads((t / "data2" / "changes.json").read_text())), 2)
            self.assertEqual({k: v for k, v in m["counts"].items() if v}, {"crashes": 1, "refuses-install": 1})
            self.assertEqual(m["tools"][1]["tool_version"], "1.0.0")
            flaky = check(False, exit_=1, install="npm error code ETIMEDOUT")
            put("r2", "x", latest=OK, alias=ALIAS_OK)
            put("r2", "y", latest=flaky, alias=ALIAS_OK)
            m = c.collect(t / "r2", t / "data", t / "fixtures", "u", "2026-12-23T08:00:00Z")
            x, y = m["tools"]
            self.assertEqual((x["verdict"], x["since"]), ("works", "2026-12-23"))
            self.assertEqual((y["verdict"], y["since"], y["stale"]), ("refuses-install", "2026-12-22", True))
            ch = json.loads((t / "data" / "changes.json").read_text())
            self.assertEqual([(a["slug"], a["from"], a["to"]) for a in ch],
                             [("x", "crashes", "works"), ("x", None, "crashes"), ("y", None, "refuses-install")])
            old = json.loads((t / "data" / "errors.json").read_text())      # x passes now: its error stays on record
            self.assertEqual({e["slug"]: e["last_seen"] for e in old.values()}, {"x": "2026-12-22", "y": "2026-12-22"})
            self.assertEqual(len(list(csv.DictReader((t / "data" / "history.csv").read_text().splitlines()))), 3)


class Next(unittest.TestCase):
    META = {"package": "x", "next_spec": "2.0.0-alpha.1", "next_tag": "alpha"}

    def entry(self, prev=None, **checks):
        return c.build_entry("x", checks, self.META, prev, "2026-12-22", set())

    def test_never_changes_the_verdict(self):
        pre = check(True, version="2.0.0-alpha.1")
        e = self.entry(latest=BAD, alias=ALIAS_OK, next=pre)
        self.assertEqual((e["verdict"], e["tool_version"], e["fix"]["next"], e["checks"]["next"]["pass"]), ("crashes", "1.0.0", "pass", True))
        self.assertEqual((e["next"]["version"], e["next"]["tag"], e["next"]["error"]), ("2.0.0-alpha.1", "alpha", None))
        self.assertIn("The pre-release 2.0.0-alpha.1 (npm tag alpha) passed our fixture on TypeScript 7.1: npm i -D x@2.0.0-alpha.1 typescript@latest", e["fix_text"])
        self.assertEqual(c.decide({"latest": BAD, "alias": ALIAS_BAD, "ts6": ALIAS_BAD, "next": pre}), "unclear")
        e = self.entry(latest=BAD, alias=ALIAS_OK, next=check(False, run="TypeError: still broken", version="2.0.0-alpha.1"))
        self.assertEqual((e["fix"]["next"], e["next"]["error"]), ("fail", "TypeError: still broken"))
        self.assertNotIn("pre-release", e["fix_text"])
        self.assertNotIn("next", self.entry(latest=BAD, alias=ALIAS_OK)["fix"])

    def test_change_entry(self):
        good, bad = check(True, version="2.0.0-alpha.1"), check(False, version="2.0.0-alpha.1")
        plain = self.entry(latest=BAD, alias=ALIAS_OK)
        failed, passed = self.entry(latest=BAD, alias=ALIAS_OK, next=bad), self.entry(latest=BAD, alias=ALIAS_OK, next=good)
        ch = c.change_for(passed, failed, "2026-12-23")
        self.assertEqual((ch["from"], ch["to"], ch["next"]), ("crashes", "crashes", "pass"))
        self.assertIn("the pre-release 2.0.0-alpha.1 (npm tag alpha) passed our fixture", ch["text"])
        self.assertEqual(c.change_for(passed, plain, "2026-12-23")["next"], "pass")
        self.assertIsNone(c.change_for(passed, passed, "2026-12-23"))
        self.assertIsNone(c.change_for(plain, passed, "2026-12-23"))        # the check was taken out: not news
        first = c.change_for(passed, None, "2026-12-23")
        self.assertIn("first tested", first["text"])
        self.assertIn("pre-release", first["text"])


class Errors(unittest.TestCase):
    def test_nothing_is_ever_removed(self):
        a = {"slug": "x", "name": "x", "tool_version": "1.0.0", "error": "Error: a", "error_slug": "x-a", "verdict": "crashes", "checks": {}}
        e = c.update_errors({}, [a], "2026-12-22")
        e = c.update_errors(e, [dict(a, error="Error: b", error_slug="x-b", tool_version="1.1.0")], "2026-12-23")
        e = c.update_errors(e, [dict(a, error=None, error_slug=None, tool_version="2.0.0")], "2026-12-24")
        self.assertEqual({k: (v["tool_version"], v["first_seen"], v["last_seen"]) for k, v in e.items()},
                         {"x-a": ("1.0.0", "2026-12-22", "2026-12-22"), "x-b": ("1.1.0", "2026-12-23", "2026-12-23")})
        e = c.update_errors(e, [dict(a, tool_version="3.0.0")], "2026-12-25")
        self.assertEqual((e["x-a"]["tool_version"], e["x-a"]["first_seen"], e["x-a"]["last_seen"]), ("3.0.0", "2026-12-22", "2026-12-25"))


class Readme(unittest.TestCase):
    MATRIX = {"generated_at": "2026-12-22T08:00:00Z", "environment": {"typescript_latest": "7.1.2"}, "tools": [
        {"slug": "b", "name": "z|[x](https://evil.test)", "tool_version": "1", "verdict": "crashes", "fix": {"alias": "pass", "next": "pass"},
         "checks": {"alias": {"legacy_peer_deps": True}}, "next": {"version": "2.0.0-alpha.1"}},
        {"slug": "a", "name": "@scope/a", "tool_version": "2", "verdict": "works", "fix": {"alias": "not-needed"}}]}

    def test_only_the_block_changes(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "README.md"
            f.write_text(f"before\n{readme.START}\nold\n{readme.END}\nafter\n")
            self.assertTrue(readme.update(f, self.MATRIX))
            once = f.read_text()
            self.assertTrue(readme.update(f, self.MATRIX))
            self.assertEqual(once, f.read_text())
            self.assertTrue(once.startswith("before\n") and once.endswith("\nafter\n"))
            self.assertNotIn("old", once)
            rows = [x for x in once.splitlines() if x.startswith("| [")]
            self.assertIn("scope/a](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/a/) | 2 | ✅ Passed | Nothing to fix |", rows[0])
            self.assertTrue(rows[1].endswith("| ❌ Installs, then fails | TypeScript 6 alias with `--legacy-peer-deps` or pre-release `2.0.0-alpha.1` |"))
            self.assertNotIn("[x](", rows[1])
            for bad in ("no markers", readme.END + readme.START, readme.START * 2 + readme.END):
                f.write_text(bad)
                self.assertFalse(readme.update(f, self.MATRIX))
                self.assertEqual(f.read_text(), bad)


if __name__ == "__main__":
    unittest.main()
