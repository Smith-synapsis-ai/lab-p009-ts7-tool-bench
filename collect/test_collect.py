"""Run from the repo root: python3 -m unittest discover collect   (standard library only)"""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect as c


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

    def test_first_line_wins_and_length(self):
        self.assertEqual(c.pick_error("ok\nError: tool requires the TypeScript compiler API.\nTypeScript 7 does not support it"), "Error: tool requires the TypeScript compiler API.")
        self.assertEqual(len(c.pick_error("Error: " + "x" * 900)), 300)
        self.assertIsNone(c.pick_error("all good\nTests: 1 failed, 1 total"))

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
                (t / "fixtures" / s / "tool.json").write_text(json.dumps({"slug": s, "package": s, "uses_ts_api": True, "command": "npx x"}))

            def put(d, slug, **checks):
                for mode, r in checks.items():
                    p = t / d / f"r-{slug}" / slug / mode
                    p.mkdir(parents=True)
                    (p / "result.json").write_text(json.dumps(r))
            put("r1", "x", latest=BAD, alias=ALIAS_OK)
            put("r1", "y", latest=REFUSED, forced=BAD, alias=ALIAS_OK)
            m = c.collect(t / "r1", t / "data", t / "fixtures", "u", "2026-12-22T08:00:00Z")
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
            self.assertEqual(len(list(csv.DictReader((t / "data" / "history.csv").read_text().splitlines()))), 3)


if __name__ == "__main__":
    unittest.main()
