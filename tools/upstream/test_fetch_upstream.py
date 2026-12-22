"""python3 -m unittest tools/upstream/test_fetch_upstream.py (no network)"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fetch_upstream as f  # noqa: E402

DOC = {"dist-tags": {"latest": "1.0.0", "next": "2.0.0-rc.1"}, "time": {},
       "versions": {"1.0.0": {"peerDependencies": {"typescript": ">=4"}}, "2.0.0-rc.1": {"peerDependencies": {"typescript": "^7.1.0"}}}}
PICK = {"package": "x", "repo": "a/b", "issue": "#1", "other_issues": [], "official_guidance": None, "ready": None, "notes": ""}


class Ranges(unittest.TestCase):
    def test_admits(self):
        yes = [">=5", "*", "", "^7", "~7.1.0", "^5.0.0 || ^6.0.0 || ^7.1.0", ">=7.1.2 || >=7.2.0-0", ">=7.1.0-beta", ">=4 <8", "> 3.6.0",
               ">= 4.3.x", "7", "7.x", "7.1.x", "2 || 3 || 7", "5 - 7", "^7.1.2", ">=7.1.1-rc || >=7.2.0-0", "npm:typescript@>=7.1.0-beta"]
        no = [">=4.8.4 <6.1.0", ">=4.3 <7", "^5.x", "^5.4.4", "~6.0.2", "6.0.3", ">=6.0 <6.1", "5.0.x || 6.0.x", "~7.0.0", "^6", "<7", "5 - 6",
              ">=5.4.0 <7", "^5.7.2 || ^6.0.3", ">7.1.2", "7.1.1-rc", ">=7.2.0-0"]
        for r in yes:
            self.assertTrue(f.admits(r, "7.1.2"), r)
        for r in no:
            self.assertFalse(f.admits(r, "7.1.2"), r)
        self.assertIsNone(f.admits(None, "7.1.2"))
        self.assertIsNone(f.admits("workspace:*", "7.1.2"))

    def test_zero_major_caret(self):
        self.assertTrue(f.admits("^0.31.3", "0.31.9"))
        self.assertFalse(f.admits("^0.31.3", "0.32.0"))

    def test_open_ended(self):
        for r in [">=2.7", "*", ">3.6.0", ">=5.0.0", ">= 4.3.x"]:
            self.assertTrue(f.open_ended(r), r)
        for r in [">=7.1.2 || >=7.2.0-0", "^7", "^5 || ^6 || ^7", ">=4 <8", "<7", ">=7.1.0-beta"]:
            self.assertFalse(f.open_ended(r), r)


class Build(unittest.TestCase):
    def test_new_tag_is_found_and_open_range_is_not_evidence(self):
        tools, stale = f.build({"x": PICK}, {}, "7.1.2", {"x": DOC}, {("a/b", 1): {"url": "https://github.com/a/b/issues/1"}})
        self.assertEqual(tools["x"]["ts7_ready_release"]["tag"], "next")
        self.assertTrue(tools["x"]["npm"]["peer_open_ended"])
        self.assertEqual(stale, [])

    def test_failures_keep_old_values(self):
        old = {"tools": {"x": {"issue": {"url": "https://github.com/a/b/issues/1", "title": "old"}, "other_issues": [], "npm": f.npm_facts(DOC, "7.1.2")}}}
        tools, stale = f.build({"x": PICK}, old, "7.1.2", {"x": None}, {})
        self.assertEqual(tools["x"]["issue"]["title"], "old")
        self.assertEqual(tools["x"]["npm"]["latest"], "1.0.0")
        self.assertEqual(len(stale), 2)


if __name__ == "__main__":
    unittest.main()
