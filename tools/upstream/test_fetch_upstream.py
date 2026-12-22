"""python3 -m unittest tools/upstream/test_fetch_upstream.py (no network)"""
import json
import pathlib
import re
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

    def test_states_in_notes_come_from_github(self):
        pick = {**PICK, "other_issues": ["#2", "#3"], "notes": "See {#1}, {#2} and {#3}.", "official_guidance": {"url": "u", "summary": "Wait for {#1}."}}
        at = "https://github.com/a/b/pull/"
        items = {("a/b", 1): {"url": at + "1", "state": "open", "draft": True}, ("a/b", 2): {"url": at + "2", "state": "merged", "closed": "2026-12-22", "draft": True},
                 ("a/b", 3): {"url": at + "3", "state": "open"}}
        row = f.build({"x": pick}, {}, "7.1.2", {"x": DOC}, items)[0]["x"]
        self.assertEqual(row["notes"], "See #1 (open draft), #2 (merged 22 Dec 2026) and #3 (open).")
        self.assertEqual(row["official_guidance"]["summary"], "Wait for #1 (open draft).")
        self.assertEqual(f.fill("See {#9}.", {}), "See #9.")

    def test_no_state_is_typed_by_hand(self):
        """Found on 22 Dec 2026: two pull requests shown as open had been merged for hours."""
        source = json.loads((pathlib.Path(f.HERE) / "issues.json").read_text(encoding="utf-8"))
        for slug, pick in source["tools"].items():
            text = pick["notes"] + " " + ((pick["official_guidance"] or {}).get("summary") or "")
            self.assertIsNone(re.search(r"\bopen\b(?!-ended)|\bdraft|\bunmerged\b|none is merged", text, re.I), f"{slug}: write {{#123}} instead: {text}")
            listed = {pick["issue"], *pick["other_issues"]}
            self.assertLessEqual(set(f.REF.findall(text)), listed, f"{slug}: a number in braces must be in issue or other_issues")


if __name__ == "__main__":
    unittest.main()
