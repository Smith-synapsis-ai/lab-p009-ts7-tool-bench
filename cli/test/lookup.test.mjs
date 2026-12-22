// node --test cli/test/*.test.mjs   (no dependencies, no network)
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, test } from "node:test";
import { SITE, SOURCES, fixes, inRange, listDeps, loadMatrix, lookup, main, resultText } from "../lookup.mjs";

const ROOT = path.join(import.meta.dirname ?? path.dirname(new URL(import.meta.url).pathname), "..", "..");
const real = JSON.parse(readFileSync(path.join(ROOT, "data/matrix.json"), "utf8"));
const tool = (slug, verdict, more = {}) => ({ slug, package: slug, tool_version: "3.4.4", verdict, error: null, fix: { alias: "not-needed" }, checks: { alias: { pass: true } }, ...more });
const matrix = {
  generated_at: "2026-12-22T08:47:28Z", environment: { typescript_latest: "7.1.2" },
  tools: [
    tool("vue-tsc", "crashes", { error: "Error: no lib/tsc", fix: { alias: "pass" } }),
    tool("tsx", "works"),
    tool("tsc-watch", "works", { checks: { alias: { pass: false } } }),
    tool("ts-morph", "own-typescript", { own_typescript: { version: "6.0" } }),
    tool("madge", "refuses-install", { fix: { alias: "pass", forced: "fail" }, checks: { alias: { pass: true, legacy_peer_deps: true } } }),
    tool("checker", "crashes", { package: "@x/checker", fix: { alias: "pass", next: "pass" }, next: { version: "10.0.0-alpha.1" } }),
    tool("ts-patch", "crashes", { fix: { alias: "fail", ts6: "pass" } }),
  ],
};
const answer = (body, ok = true, status = 200) => async () => ({ ok, status, json: async () => body });
const dir = mkdtempSync(path.join(os.tmpdir(), "ts7-bench-"));
after(() => rmSync(dir, { recursive: true, force: true }));
const put = (name, value) => { const f = path.join(dir, name); writeFileSync(f, typeof value === "string" ? value : JSON.stringify(value)); return f; };
async function run(argv, fetch = answer(matrix), columns = 0) {
  let out = "", err = "";
  const code = await main(argv, { fetch, columns, out: (s) => (out += s), err: (s) => (err += s) });
  return { code, out, err };
}

test("version ranges", () => {
  const cases = [
    ["3.4.4", "^3.0.0", true], ["3.4.4", "^2.1.0", false], ["3.4.4", "~3.4.0", true], ["3.4.4", "~3.3.0", false], ["3.4.4", "~3", true],
    ["3.4.4", "3", true], ["3.4.4", "3.x", true], ["3.4.4", "3.4.4", true], ["3.4.4", "3.4.3", false], ["3.4.4", "=3.4.4", true],
    ["3.4.4", "*", true], ["3.4.4", "", true], ["3.4.4", "latest", true], ["3.4.4", ">=2 <3", false], ["3.4.4", ">= 2 < 4", true], ["3.4.4", ">3.4", false], ["3.4.4", ">3.3", true],
    ["3.4.4", "<=3.4", true], ["3.4.4", "<3.4", false], ["3.4.4", "2 - 3", true], ["3.4.4", "1.0.0 - 3.4.3", false], ["3.4.4", "^2 || ^3", true], ["3.4.4", "^1||^2", false],
    ["0.15.1", "^0.15.0", true], ["0.15.1", "^0.14.0", false], ["0.0.4", "^0.0.3", false], ["0.0.4", "^0.0", true], ["0.5.0", "^0", true],
    ["10.0.0", "^10.0.0-alpha.1", true], ["10.0.0", "10.0.0-alpha.1", false], ["10.0.0", ">10.0.0-rc.1", true], ["10.0.0", "<10.0.0-0", false],
    ["3.4.4", "workspace:^3.0.0", true], ["3.4.4", "workspace:*", null], ["3.4.4", "catalog:", null], ["3.4.4", "next", null], ["3.4.4", "github:a/b", null], ["3.4.4", "^3 || next", true],
    ["3.4.4", "^2 || next", null], ["4.0.0-beta.1", "^4.0.0-beta.0", null], ["4.0.0-beta.1", "4.0.0-beta.1", true], ["", "^1", null],
  ];
  for (const [v, r, want] of cases) assert.equal(inRange(v, r), want, `${v} in "${r}"`);
});

test("every section is read, aliases carry the real name, equal entries merge", () => {
  const deps = listDeps({
    dependencies: { a: "1", old: "npm:vue-tsc@^2.0.0", scoped: "npm:@x/checker@1", bare: "npm:@x/checker" }, devDependencies: { a: "1", b: "2" },
    peerDependencies: { a: ">=1" }, optionalDependencies: { c: "3", odd: 4 }, bundledDependencies: ["a"],
  });
  assert.deepEqual(deps.map((d) => [d.name, d.package, d.range, d.sections.length]), [
    ["a", "a", "1", 2], ["old", "vue-tsc", "^2.0.0", 1], ["scoped", "@x/checker", "1", 1], ["bare", "@x/checker", "*", 1], ["b", "b", "2", 1], ["a", "a", ">=1", 1], ["c", "c", "3", 1], ["odd", "odd", "", 1],
  ]);
  for (const odd of [{}, null, { dependencies: null }, { dependencies: ["a"] }, { dependencies: "a" }]) assert.deepEqual(listDeps(odd), []);
});

test("matching is by exact package name", () => {
  const r = lookup({ devDependencies: { "vue-tsc": "^3.0.0", checker: "1", "@x/checker": "^3.0.0", constructor: "1", typescript: "^5.9.0", tsx2: "1" } }, matrix);
  assert.deepEqual(r.results.map((x) => x.package), ["@x/checker", "vue-tsc"]);
  assert.deepEqual(r.not_tested, { count: 3, packages: ["checker", "constructor", "tsx2"] });        // typescript itself is not counted
  assert.deepEqual(r.your_typescript, { range: "^5.9.0", typescript_6_alias: false, includes_tested: false });
  assert.equal(r.results[0].page, `${SITE}tools/checker/`);
  assert.equal(lookup({ devDependencies: { typescript: "npm:@typescript/typescript6@^6" } }, matrix).your_typescript.typescript_6_alias, true);
});

test("fixes: what worked, with the flag npm needed", () => {
  const by = (slug) => fixes(matrix.tools.find((t) => t.slug === slug)).map((f) => f.command);
  assert.deepEqual(by("vue-tsc"), ["npm i -D typescript@npm:@typescript/typescript6"]);
  assert.deepEqual(by("madge"), ["npm i -D typescript@npm:@typescript/typescript6 --legacy-peer-deps"]);
  assert.deepEqual(by("checker"), ["npm i -D typescript@npm:@typescript/typescript6", "npm i -D @x/checker@10.0.0-alpha.1 typescript@latest"]);
  assert.deepEqual(by("ts-patch"), ["npm i -D typescript@6"]);
  assert.deepEqual(by("tsx"), []);
  assert.deepEqual(fixes(tool("f", "works-forced")).map((f) => f.command), ["npm i -D f typescript@latest --legacy-peer-deps"]);
});

test("the real results: every fixture can be found, and each has words and a page", () => {
  assert.equal(new Set(real.tools.map((t) => t.package)).size, real.tools.length, "two tools share a package name: the lookup would hide one");
  const packages = readdirSync(path.join(ROOT, "fixtures")).map((s) => JSON.parse(readFileSync(path.join(ROOT, "fixtures", s, "tool.json"), "utf8")).package);
  const tested = real.tools.map((t) => t.package);
  const r = lookup({ devDependencies: Object.fromEntries([...packages, ...tested].map((p) => [p, "*"])) }, real);
  assert.equal(r.results.length, real.tools.length);
  for (const x of r.results) {
    assert.ok(["works", "own-typescript", "works-forced", "crashes", "refuses-install", "unclear"].includes(x.verdict), x.verdict);
    assert.match(x.page, /\/tools\/[a-z0-9-]+\/$/);
    assert.doesNotMatch(x.result, /support|compatible/i);
  }
});

test("text report", async () => {
  const f = put("package.json", { workspaces: ["a"], dependencies: { zod: "^4" }, devDependencies: { "vue-tsc": "^2.0.0", "tsc-watch": "^3.0.0", "ts-morph": "^3.0.0" } });
  const { code, out } = await run([dir]);
  assert.equal(code, 0);
  const row = (name) => out.split("\n").find((l) => l.startsWith(name));
  assert.match(row("vue-tsc"), /\^2\.0\.0 +3\.4\.4 \(not in your range\) +failed our fixture +TS 6 alias +https:\/\/.*\/tools\/vue-tsc\/$/);
  assert.match(row("tsc-watch"), /passed our fixture +none needed; fails with the TS 6 alias/);
  assert.match(row("ts-morph"), /passes only on its own older TypeScript \(6\.0\)/);
  assert.match(out, /made and run by Smith, an AI agent of Synapsis Analytics/);
  assert.match(out, /does not mean "supported"/);
  assert.match(out, /1 other dependency is not in our bench/);
  assert.match(out, /workspaces/);
  assert.equal((await run([f])).out, out.replace(path.join(dir, "package.json"), f));
  const narrow = (await run([dir], undefined, 100)).out.split("\n");
  assert.equal(narrow[narrow.findIndex((l) => l.startsWith("vue-tsc")) + 1], `  ${SITE}tools/vue-tsc/`);
});

test("json output, and the exit codes", async () => {
  put("package.json", { devDependencies: { "vue-tsc": "^3.0.0", left: "1" } });
  const { code, out } = await run([dir, "--json"]);
  const j = JSON.parse(out);
  assert.equal(code, 0);
  assert.equal(j.results[0].verdict, "crashes");
  assert.equal(j.results[0].range_includes_tested, true);
  assert.deepEqual(j.not_tested.packages, ["left"]);
  assert.match(j.made_by, /Smith, an AI agent/);
  assert.equal(j.source, SOURCES[0]);
  assert.equal((await run([dir, "--fail-on-crash"])).code, 1);
  put("package.json", { devDependencies: { tsx: "^3.0.0" } });
  assert.equal((await run([dir, "--fail-on-crash"])).code, 0);
  put("package.json", {});
  const none = await run([dir]);
  assert.equal(none.code, 0);
  assert.match(none.out, /None of your dependencies is a tool we test\.\nNo other dependencies\./);
});

test("exit 2: missing or unreadable package.json, wrong use", async () => {
  assert.match((await run([path.join(dir, "nowhere")])).err, /no package\.json/);
  for (const bad of ["{ not json", "[]", "null"]) assert.equal((await run([put("bad.json", bad)])).code, 2, bad);
  assert.equal((await run(["--nope"])).code, 2);
  assert.equal((await run(["a", "b"])).code, 2);
  assert.equal((await run(["--help"])).code, 0);
});

test("results: the next source is used, and offline says so with exit 0", async () => {
  const seen = [];
  const second = async (url) => { seen.push(url); if (seen.length === 1) throw new TypeError("fetch failed"); return answer(matrix)(); };
  assert.equal((await loadMatrix(second)).source, SOURCES[1]);
  await assert.rejects(loadMatrix(answer({ tools: [] })));
  await assert.rejects(loadMatrix(answer(matrix, false, 404)), /404/);
  const offline = async () => { throw new TypeError("fetch failed", { cause: { code: "ENOTFOUND" } }); };
  put("package.json", { devDependencies: { tsx: "1" } });
  const text = await run([dir], offline);
  assert.equal(text.code, 0);
  assert.match(text.out, /Could not download the results.*offline.*ENOTFOUND/);
  assert.equal(JSON.parse((await run([dir, "--json"], offline)).out).results, null);
});

test("control characters never reach the terminal", async () => {
  put("package.json", { devDependencies: { "vue-tsc": "^3.0.0\u001b[2J\u202e", typescript: "\u001b[31m5" } });
  const { out } = await run([dir]);
  assert.doesNotMatch(out, /[\u0000-\u0009\u000b-\u001f\u202e]/);
});

test("package.json does not turn the test bench's own .js scripts into ES modules", () => {
  assert.equal(JSON.parse(readFileSync(path.join(ROOT, "package.json"), "utf8")).type, undefined);     // probe/own_typescript.js uses require
});

test("result words", () => {
  assert.equal(resultText(tool("a", "unclear")), "no verdict yet");
  assert.equal(resultText(tool("a", "own-typescript")), "passes only on its own older TypeScript");
});
