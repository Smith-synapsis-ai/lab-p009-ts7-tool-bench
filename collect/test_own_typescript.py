"""Tests of probe/own_typescript.js on small fake node_modules folders (needs node, which GitHub runners have)."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect as c

SCRIPT = Path(__file__).resolve().parent.parent / "probe" / "own_typescript.js"


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class OwnTypeScript(unittest.TestCase):
    def look(self, tool, packages, files=()):
        """packages: {folder in node_modules: package.json}; the project's typescript 7.1.2 is always there."""
        with tempfile.TemporaryDirectory() as t:
            nm = Path(t) / "node_modules"
            for folder, meta in {"typescript": {"name": "typescript", "version": "7.1.2"}, **packages}.items():
                (nm / folder).mkdir(parents=True, exist_ok=True)
                (nm / folder / "package.json").write_text(json.dumps({"name": folder, **meta}))
            for f in files:
                (nm / f).parent.mkdir(parents=True, exist_ok=True)
                (nm / f).write_text('var versionMajorMinor = "4.5";\n' + " " * 1_600_000)
            out = subprocess.run(["node", str(SCRIPT), tool], cwd=t, capture_output=True, text=True, check=True)
            return json.loads(out.stdout)

    def verdict(self, own):
        check = {"install": {"exit": 0}, "pass": True, "tool_typescript": own}
        return c.decide({"latest": check, "alias": check}), (c.own_typescript(check) or {}).get("version")

    def test_bundled_two_steps_away(self):  # ts-prune
        own = self.look("ts-prune", {"ts-prune": {"dependencies": {"ts-morph": "1"}}, "ts-morph": {"dependencies": {"@ts-morph/common": "1"}},
                                     "@ts-morph/common": {}}, ["@ts-morph/common/dist/typescript.js"])
        self.assertEqual(own["bundled"], [{"file": "@ts-morph/common/dist/typescript.js", "version": "4.5"}])
        self.assertEqual(self.verdict(own), ("own-typescript", "4.5"))

    def test_nested_two_steps_away_also_under_an_alias(self):
        ts6 = {"name": "typescript", "version": "6.0.3"}
        own = self.look("x", {"x": {"dependencies": {"a": "1"}}, "a": {"dependencies": {"typescript": "6"}}, "a/node_modules/typescript": ts6})
        self.assertEqual(self.verdict(own), ("own-typescript", "6.0.3"))
        own = self.look("x", {"x": {"dependencies": {"@typescript/old": "6"}}, "@typescript/old": ts6})
        self.assertEqual(self.verdict(own), ("own-typescript", "6.0.3"))

    def test_only_what_the_tool_reaches(self):
        """A copy that belongs to another package of the fixture, or to a peer, says nothing about the tool. Cycles end."""
        own = self.look("x", {"x": {"dependencies": {"a": "1", "typescript": "7", "missing": "1"}, "peerDependencies": {"other": "1"}}, "a": {"dependencies": {"x": "1"}},
                              "other": {"dependencies": {"typescript": "5"}}, "other/node_modules/typescript": {"name": "typescript", "version": "5.9.3"}},
                        ["other/dist/typescript.js"])
        self.assertEqual((own["resolved"]["version"], own["nested"], own["bundled"]), ("7.1.2", [], []))
        self.assertEqual(self.verdict(own), ("works", None))


if __name__ == "__main__":
    unittest.main()
