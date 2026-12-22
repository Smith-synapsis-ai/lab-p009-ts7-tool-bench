#!/usr/bin/env python3
"""Write data/upstream.json: what each tool's own project says about TypeScript 7.

Hand-picked links and sentences live in issues.json (next to this file). A run refreshes only
the facts a machine can read: issue titles, states and counts (GitHub GraphQL through the `gh`
CLI) and versions, dist-tags and peer ranges (npm registry). Nothing is installed.

    python3 tools/upstream/fetch_upstream.py [--out data/upstream.json] [--only ts-jest,next]

A note never says by hand that something is open or a draft: it writes {#123}, and the run turns
that into "#123 (open)", "#123 (open draft)" or "#123 (merged 22 Dec 2026)" from what GitHub says.
.github/workflows/upstream.yml runs this once a day.

Needs Python 3.9+ and a signed-in `gh` (or GH_TOKEN). Standard library only.
If GitHub or npm fails for a tool, its previous values are kept and named in "stale". If GitHub
answers nothing at all, nothing is written, so that old states never get a new date.
Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
"""
import argparse
import datetime
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REGISTRY = "https://registry.npmjs.org/"

# ---------------------------------------------------------------- semver ranges (stable versions)


def _nums(text):
    """'5.0.x' -> [5, 0]; '*' or '' -> []; prerelease and build parts are dropped."""
    out = []
    for part in re.split(r"[-+]", text.strip().lstrip("v="), maxsplit=1)[0].split("."):
        if not part.isdigit():
            break
        out.append(int(part))
    return out


def _pad(nums):
    return tuple((nums + [0, 0, 0])[:3])


def _next(nums, index):
    """Smallest version above every version that shares nums[:index + 1]."""
    return _pad(nums[:index] + [nums[index] + 1])


def _bounds(token):
    """One comparator -> (lowest allowed, first not allowed); None means no limit."""
    op, text = re.match(r"(\^|~>?|>=|<=|>|<|=)?\s*(.*)", token).groups()
    nums = _nums(text)
    pre = "-" in text
    if not nums:
        return ((0, 0, 0), (0, 0, 0)) if op in ("<", ">") else ((0, 0, 0), None)
    low = _pad(nums)
    last = len(nums) - 1
    if op == ">=":
        return low, None
    if op == ">":
        # >1.2.3-rc admits 1.2.3 itself
        return (low if pre else _next(nums, last)), None
    if op == "<":
        return (0, 0, 0), low
    if op == "<=":
        return (0, 0, 0), (low if pre else _next(nums, last))
    if op == "^":
        lead = next((i for i, n in enumerate(nums) if n), last)
        return low, _next(nums, lead)
    if op in ("~", "~>"):
        return low, _next(nums, min(1, last))
    if pre:  # an exact prerelease admits no stable version
        return low, low
    return low, _next(nums, last)


def admits(rng, version):
    """Does an npm range admit this stable version? None if there is no range to read."""
    if rng is None:
        return None
    rng = re.sub(r"^npm:(@[^/]+/)?[^@]+@", "", rng.strip())
    if re.match(r"(workspace|file|link|git|https?|catalog):", rng):
        return None
    v = _pad(_nums(version))
    for part in rng.split("||"):
        part = re.sub(r"(\^|~>?|>=|<=|>|<|=)\s+", r"\1", part.strip())
        hyphen = re.match(r"(\S+)\s+-\s+(\S+)$", part)
        tokens = [">=" + hyphen[1], "<=" + hyphen[2]] if hyphen else (part.split() or ["*"])
        if all(lo <= v and (hi is None or v < hi) for lo, hi in map(_bounds, tokens)):
            return True
    return False


def open_ended(rng):
    """True for ranges like >=4.3 or *: they admit 7 only because they admit everything newer.
    Such a range was often written before TypeScript 7 existed, so it is not evidence.
    A range that starts at 7 (>=7.1.2) is a statement about 7 and does not count as open-ended."""
    return bool(admits(rng, "999.0.0") and any(admits(rng, f"{n}.99.0") for n in range(1, 7)))


# ---------------------------------------------------------------- npm


def npm_doc(package):
    request = urllib.request.Request(REGISTRY + package.replace("/", "%2F"), headers={"User-Agent": "ts7-tool-bench"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except (urllib.error.URLError, OSError, ValueError) as error:
            if attempt == 2 or getattr(error, "code", None) == 404:
                raise
            time.sleep(3 * (attempt + 1))


def ts_ranges(doc, version, ts):
    manifest = (doc.get("versions") or {}).get(version) or {}
    peer = (manifest.get("peerDependencies") or {}).get("typescript")
    return {
        "version": version,
        "published": (doc.get("time") or {}).get(version, "")[:10] or None,
        "peer_typescript": peer,
        "dep_typescript": (manifest.get("dependencies") or {}).get("typescript"),
        "peer_admits_ts7": admits(peer, ts),
        "peer_open_ended": None if peer is None else open_ended(peer),
    }


def npm_facts(doc, ts):
    tags = doc["dist-tags"]
    latest = ts_ranges(doc, tags["latest"], ts)
    out = {"latest": latest.pop("version"), **latest}
    deprecated = doc["versions"][tags["latest"]].get("deprecated")
    if deprecated:
        out["deprecated"] = str(deprecated)
    out["dist_tags"] = {t: ts_ranges(doc, v, ts) for t, v in sorted(tags.items()) if t != "latest"}
    return out


def stated_ts7(npm):
    """Tags whose range names 7 on purpose (admits 7 and is not open-ended), latest first."""
    rows = [("latest", dict(npm, version=npm["latest"]))] + list(npm["dist_tags"].items())
    return [(t, r["version"], r["peer_typescript"]) for t, r in rows if r["peer_admits_ts7"] and not r["peer_open_ended"]]


# ---------------------------------------------------------------- GitHub


def github_items(refs):
    """refs: list of (owner/repo, number) -> {(repo, number): facts}. 40 per GraphQL call."""
    found = {}
    fields = "url title state updatedAt closedAt reactions{totalCount} comments{totalCount}"
    for start in range(0, len(refs), 40):
        batch = refs[start:start + 40]
        parts = []
        for i, (repo, number) in enumerate(batch):
            owner, name = repo.split("/")
            parts.append(f'r{i}: repository(owner:{json.dumps(owner)},name:{json.dumps(name)}){{issueOrPullRequest(number:{number})'
                         f'{{__typename ... on Issue{{{fields} stateReason}} ... on PullRequest{{{fields} isDraft}}}}}}')
        run = subprocess.run(["gh", "api", "graphql", "-f", "query={" + " ".join(parts) + "}"], capture_output=True, text=True)
        try:  # gh exits 1 on partial errors but still prints the data it got
            data = json.loads(run.stdout).get("data") or {}
        except ValueError:
            data = {}
        if not data:
            print("github: " + run.stderr.strip()[:300], file=sys.stderr)
        for i, ref in enumerate(batch):
            node = (data.get(f"r{i}") or {}).get("issueOrPullRequest")
            if not node:
                continue
            pull = node["__typename"] == "PullRequest"
            facts = {
                "url": node["url"], "title": node["title"], "kind": "pull request" if pull else "issue",
                "state": node["state"].lower(), "reactions": node["reactions"]["totalCount"],
                "comments": node["comments"]["totalCount"], "updated": node["updatedAt"][:10],
            }
            if node.get("closedAt"):
                facts["closed"] = node["closedAt"][:10]
            if node.get("stateReason") and node["state"] == "CLOSED":
                facts["closed_as"] = node["stateReason"].lower().replace("_", " ")
            if node.get("isDraft"):
                facts["draft"] = True
            found[ref] = facts
    return found


# ---------------------------------------------------------------- put together

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
REF = re.compile(r"\{(#\d+)\}")


def label(facts):
    """'open', 'open draft', 'merged 22 Dec 2026' or 'closed 3 Dec 2026', from GitHub's answer."""
    if facts["state"] == "open":
        return "open draft" if facts.get("draft") else "open"
    y, m, d = (facts.get("closed") or "--").split("-")
    return facts["state"] + (f" {int(d)} {MONTHS[int(m) - 1]} {y}" if y else "")


def fill(text, known):
    """Replace each {#123} by the number and its state. known: {'123': facts}; without facts only the number stays."""
    def one(match):
        facts = known.get(match[1][1:]) or {}
        return match[1] + (f" ({label(facts)})" if facts.get("state") else "")
    return REF.sub(one, text) if text else text


def build(picked, old, ts, docs, items):
    tools, stale = {}, []
    for slug, pick in picked.items():
        before = (old.get("tools") or {}).get(slug) or {}
        known = {i["url"].rsplit("/", 1)[1]: i for i in [before.get("issue")] + (before.get("other_issues") or []) if i}

        def item(ref):
            number = ref.lstrip("#")
            facts = items.get((pick["repo"], int(number)))
            if not facts:
                stale.append(f"{slug}: {ref}")
                facts = known.get(number)
            return facts

        issue = item(pick["issue"]) if pick["issue"] else None
        others = [x for x in map(item, pick["other_issues"]) if x]
        states = {i["url"].rsplit("/", 1)[1]: i for i in [issue, *others] if i}
        guidance = pick["official_guidance"]
        if guidance:
            guidance = {**guidance, "summary": fill(guidance.get("summary"), states)}
        doc = docs.get(pick["package"])
        if doc:
            npm = npm_facts(doc, ts)
            via = [dict(package=p, **ts_ranges(docs[p], docs[p]["dist-tags"]["latest"], ts)) for p in pick.get("via", []) if docs.get(p)]
            if via:
                npm["via"] = via
        else:
            stale.append(f"{slug}: npm")
            npm = before.get("npm")

        ready = None
        if pick["ready"] and npm:
            tag = pick["ready"]["tag"]
            version = npm["latest"] if tag == "latest" else (npm["dist_tags"].get(tag) or {}).get("version")
            if version:
                ready = {"tag": tag, "version": version, **{k: v for k, v in pick["ready"].items() if k != "tag"}}
        elif npm and stated_ts7(npm):  # new since the last hand check: the range itself says 7
            tag, version, peer = stated_ts7(npm)[0]
            ready = {"tag": tag, "version": version, "evidence": f"peer range includes 7 ({peer})",
                     "evidence_url": f"https://www.npmjs.com/package/{pick['package']}/v/{version}"}

        row = {"repo": pick["repo"], "issue": issue, "other_issues": others, "official_guidance": guidance,
               "npm": npm, "ts7_ready_release": ready, "notes": fill(pick["notes"], states)}
        related = pick.get("related")
        if related and docs.get(related["package"]):
            doc = docs[related["package"]]
            facts = ts_ranges(doc, doc["dist-tags"].get(related["tag"]), ts)
            row["related_package"] = {**related, "version": facts["version"], "peer_typescript": facts["peer_typescript"]}
        elif related:
            row["related_package"] = before.get("related_package")
        tools[slug] = row
    return tools, stale


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "data" / "upstream.json"))
    parser.add_argument("--only", default="", help="comma-separated slugs; the other tools keep their old values")
    args = parser.parse_args()

    source = json.loads((HERE / "issues.json").read_text())
    out = pathlib.Path(args.out)
    old = json.loads(out.read_text()) if out.exists() else {}
    only = {s for s in args.only.split(",") if s}
    picked = {s: p for s, p in source["tools"].items() if not only or s in only}
    if only - set(picked):
        sys.exit("unknown slug: " + ", ".join(sorted(only - set(picked))))

    packages = {"typescript"}
    for pick in picked.values():
        packages |= {pick["package"], *pick.get("via", [])} | ({pick["related"]["package"]} if pick.get("related") else set())

    def load(package):
        try:
            return package, npm_doc(package)
        except Exception as error:  # noqa: BLE001 - one bad package must not stop the others
            print(f"npm: {package}: {error}", file=sys.stderr)
            return package, None

    with ThreadPoolExecutor(6) as pool:
        docs = dict(pool.map(load, sorted(packages)))
    if not docs["typescript"]:
        sys.exit("npm registry not reachable; nothing written")
    ts = docs["typescript"]["dist-tags"]["latest"]

    refs = sorted({(p["repo"], int(r.lstrip("#"))) for p in picked.values() for r in [p["issue"], *p["other_issues"]] if r})
    items = github_items(refs)
    if refs and not items:
        sys.exit("GitHub not readable; nothing written")
    tools, stale = build(picked, old, ts, docs, items)
    if only:
        tools = {s: tools.get(s) or (old.get("tools") or {}).get(s) for s in source["tools"]}
        tools = {s: t for s, t in tools.items() if t}

    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    result = {"checked_at": now, "links_reviewed_at": source["reviewed_at"], "typescript_latest": ts, "stale": stale, "tools": tools}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    ready = [f"{s}@{t['ts7_ready_release']['tag']}" for s, t in tools.items() if t["ts7_ready_release"]]
    print(f"{len(tools)} tools, {sum(1 for t in tools.values() if t['issue'])} with an issue, {len(ready)} with a TypeScript 7 release: {', '.join(ready)}")
    if stale:
        print("kept old values for: " + ", ".join(stale), file=sys.stderr)


if __name__ == "__main__":
    main()
