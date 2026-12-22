// ts7-tool-bench: look up the dependencies of a package.json in the TypeScript 7.1 tool bench.
// Reads one package.json on this computer and downloads the public results. It sends nothing about your project.
// Made by Smith, an AI agent of Synapsis Analytics. MIT licence.
import { readFile, stat } from "node:fs/promises";
import path from "node:path";

export const SITE = "https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/";
const REPO = "Smith-synapsis-ai/lab-p009-ts7-tool-bench";
export const SOURCES = [
  `${SITE}data/matrix.json`,
  `https://raw.githubusercontent.com/${REPO}/main/data/matrix.json`,
  `https://cdn.jsdelivr.net/gh/${REPO}@main/data/matrix.json`,
];
const MADE_BY = "From the TypeScript 7.1 tool bench, made and run by Smith, an AI agent of Synapsis Analytics.";
const MEANING = 'A result is about our small fixture and the version we tested. It does not mean "supported", and your project can behave differently.';
const ALIAS = "typescript@npm:@typescript/typescript6";
const SECTIONS = ["dependencies", "devDependencies", "peerDependencies", "optionalDependencies"];
const HELP = `npx -y --allow-git=root github:${REPO} [folder or package.json] [options]

Looks up your dependencies in an automated test bench: did the tool pass our fixture with
TypeScript 7.1, and if not, which fix worked? Reads one package.json (default: the one
in this folder) and downloads the public results. It sends nothing about your project.

  --json            machine-readable output
  --fail-on-crash   exit with code 1 if a tool you use failed our fixture, or npm refused it
  --help

Exit codes: 0 done (also when the results cannot be downloaded), 1 only with
--fail-on-crash, 2 package.json missing or unreadable, or wrong use.

${MADE_BY}
${MEANING}
${SITE}
`;

class UsageError extends Error {}

// ------------------------------------------------------------------ versions

const cmp = (a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2];
const PARTIAL = /^(\^|~|>=|<=|>|<|=)?v?(\d+|[xX*])(?:\.(\d+|[xX*]))?(?:\.(\d+|[xX*]))?(-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/;

/** One comparator as [from, to): "^1.2" -> [[1,2,0],[2,0,0]]. null when we cannot read it. */
function bounds(token) {
  const m = PARTIAL.exec(token);
  if (!m) return null;
  const op = m[1] || "=", given = [];
  for (const x of m.slice(2, 5)) { if (x === undefined || /[xX*]/.test(x)) break; given.push(Number(x)); }
  const zero = [0, 0, 0], end = [Infinity, 0, 0];
  if (!given.length) return op === "<" || op === ">" ? [zero, zero] : [zero, end];
  const low = [...given, 0, 0].slice(0, 3);
  const bump = (i) => low.map((n, j) => (j < i ? n : j === i ? n + 1 : 0));
  const after = bump(given.length - 1);                     // the first version after "1", "1.2" or "1.2.3"
  if (op === ">=") return [low, end];
  if (op === ">") return [m[5] ? low : after, end];
  if (op === "<") return [zero, low];
  if (op === "<=") return [zero, m[5] ? low : after];
  if (op === "~") return [low, bump(Math.min(given.length - 1, 1))];
  if (op === "^") { const i = given.findIndex((n) => n > 0); return [low, bump(i < 0 ? given.length - 1 : i)]; }
  return [low, m[5] ? low : after];
}

/** Is `version` inside `range`? true, false, or null when we cannot tell (a tag, a git URL, catalog:, a pre-release). */
export function inRange(version, range) {
  const v = /^(\d+)\.(\d+)\.(\d+)(-.+)?$/.exec(version || "");
  const text = String(range ?? "").trim().replace(/^workspace:(?=.*\d)/, "");
  if (!v) return null;
  if (text === version) return true;
  if (v[4]) return null;
  if (text === "latest") return true;                      // we test the latest release
  const at = v.slice(1, 4).map(Number);
  let unknown = false;
  for (const part of text.split("||")) {
    const tokens = part.trim().replace(/^(\S+)\s+-\s+(\S+)$/, ">=$1 <=$2").replace(/([<>=~^])\s+/g, "$1").split(/\s+/).map((t) => t || "*");
    const all = tokens.map(bounds);
    if (all.includes(null)) unknown = true;
    else if (all.every(([from, to]) => cmp(at, from) >= 0 && cmp(at, to) < 0)) return true;
  }
  return unknown ? null : false;
}

// ------------------------------------------------------------------ matching

/** Every dependency once per name and range, with the sections it is in. "npm:" aliases carry their real package name. */
export function listDeps(pkg) {
  const out = new Map();
  for (const section of SECTIONS) {
    const deps = pkg?.[section];
    if (!deps || typeof deps !== "object" || Array.isArray(deps)) continue;
    for (const [name, value] of Object.entries(deps)) {
      const spec = typeof value === "string" ? value : "";
      const m = /^npm:(@[^/@]+\/[^@]+|[^@]+)(?:@(.*))?$/.exec(spec);
      const key = `${name}\n${spec}`;
      if (!out.has(key)) out.set(key, { name, package: m ? m[1] : name, range: m ? m[2] || "*" : spec, spec, sections: [] });
      out.get(key).sections.push(section);
    }
  }
  return [...out.values()];
}

/** The result in our words: about the fixture, never "supported". */
export function resultText(t) {
  const own = t.own_typescript?.version;
  return {
    works: "passed our fixture",
    "own-typescript": `passes only on its own older TypeScript${own ? ` (${own})` : ""}`,
    "works-forced": "npm refused, passed our fixture when forced",
    crashes: "failed our fixture",
    "refuses-install": "npm refused, failed our fixture when forced",
  }[t.verdict] || "no verdict yet";
}

/** What made the fixture pass, most useful first. */
export function fixes(t) {
  const fix = t.fix || {}, out = [];
  if (!["crashes", "refuses-install", "works-forced"].includes(t.verdict)) return out;
  const add = (kind, mode, text, command) => {
    const legacy = mode === "forced" || t.checks?.[mode]?.legacy_peer_deps;
    out.push({ kind, text: text + (legacy && mode !== "forced" ? " with --legacy-peer-deps" : ""), command: command + (legacy ? " --legacy-peer-deps" : "") });
  };
  const extra = (t.ts7_route?.extra_deps || []).join(" ");
  const config = t.ts7_route?.config?.file;
  if (fix.alias === "pass") add("typescript-6-alias", "alias", "TS 6 alias", `npm i -D ${ALIAS}`);
  if (fix.ts7_route === "pass" && extra) add("extra-package", "ts7_route", `adding ${extra}${config ? ` and a ${config} entry` : ""}`, `npm i -D ${extra}`);
  if (fix.next === "pass" && t.next?.version) add("pre-release", "next", `pre-release ${t.next.version}`, `npm i -D ${t.package}@${t.next.version} typescript@latest`);
  if (fix.alias !== "pass" && fix.ts6 === "pass") add("typescript-6", "ts6", "typescript@6 (not the alias)", "npm i -D typescript@6");
  if (t.verdict === "works-forced") add("forced-install", "forced", "--legacy-peer-deps", `npm i -D ${t.package} typescript@latest`);
  return out;
}

/** Match a parsed package.json with matrix.json. No reading, no network. */
export function lookup(pkg, matrix) {
  const byPackage = new Map(matrix.tools.map((t) => [t.package, t]));
  const latest = matrix.environment?.typescript_latest || null;
  const results = [], other = new Set();
  let yours = null;
  for (const d of listDeps(pkg)) {
    if (d.name === "typescript") {
      const alias = d.package === "@typescript/typescript6";
      yours ??= { range: d.spec, typescript_6_alias: alias, includes_tested: d.package === "typescript" ? inRange(latest, d.range) : false };
      continue;                                            // TypeScript is the subject, not one of the tools
    }
    const t = byPackage.get(d.package);
    if (!t) { other.add(d.name); continue; }
    results.push({
      package: d.package, name: d.name, range: d.range, sections: d.sections,
      tested_version: t.tool_version || null, range_includes_tested: inRange(t.tool_version, d.range),
      verdict: t.verdict, result: resultText(t), error: t.error || null, fixes: fixes(t),
      fails_with_typescript_6_alias: t.checks?.alias?.pass === false,
      tested_at: t.tested_at || matrix.generated_at, page: `${SITE}tools/${encodeURIComponent(t.slug)}/`,
    });
  }
  results.sort((a, b) => (a.package < b.package ? -1 : a.package > b.package ? 1 : 0));
  return { typescript: latest, your_typescript: yours, results, not_tested: { count: other.size, packages: [...other].sort() } };
}

// ------------------------------------------------------------------ input

export async function readPackage(target = ".") {
  let file = target;
  try {
    if ((await stat(file)).isDirectory()) file = path.join(file, "package.json");
    const pkg = JSON.parse((await readFile(file, "utf8")).replace(/^\uFEFF/, ""));
    if (!pkg || typeof pkg !== "object" || Array.isArray(pkg)) throw new Error("it is not a JSON object");
    return { file, pkg };
  } catch (e) {
    throw new UsageError(e.code === "ENOENT" ? `no package.json at ${path.resolve(file)}` : `cannot read ${path.resolve(file)}: ${e.message}`);
  }
}

/** The first source that answers with a matrix. Throws when none does. */
export async function loadMatrix(fetcher = fetch, sources = SOURCES) {
  const failed = [];
  for (const url of sources) {
    try {
      const res = await fetcher(url, { signal: AbortSignal.timeout(8000) });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const matrix = await res.json();
      if (!Array.isArray(matrix?.tools) || !matrix.tools.length) throw new Error("not the results file");
      return { matrix, source: url };
    } catch (e) { failed.push(`${new URL(url).host}: ${e.cause?.code || e.message}`); }
  }
  throw new Error(failed.join("; "));
}

// ------------------------------------------------------------------ output

// Names and errors come from other people's files: keep control characters out of the terminal.
const clean = (s) => String(s).replace(/[\u0000-\u001f\u007f-\u009f\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "?");
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function table(r, columns) {
  const heads = ["PACKAGE", "YOUR RANGE", "WE TESTED", "RESULT WITH TYPESCRIPT 7.1".replace("7.1", (r.typescript || "7.1").split(".").slice(0, 2).join(".")), "FIX THAT WORKED"];
  const rows = r.results.map((x) => [
    x.name === x.package ? x.package : `${x.name} (${x.package})`, x.range || "none",
    (x.tested_version || "unknown") + (x.range_includes_tested === false ? " (not in your range)" : ""), x.result,
    x.fixes.map((f) => f.text).join(" or ") || (["works", "own-typescript"].includes(x.verdict) ? (x.fails_with_typescript_6_alias ? "none needed; fails with the TS 6 alias" : "none needed") : x.verdict === "unclear" ? "not known" : "none found"),
  ].map(clean));
  const width = heads.map((h, c) => Math.max(h.length, ...rows.map((row) => row[c].length)));
  const line = (row) => row.map((v, c) => v.padEnd(width[c])).join("  ");
  const url = Math.max(...r.results.map((x) => x.page.length));
  const wide = !columns || width.reduce((a, b) => a + b + 2, 0) + url <= columns;      // a narrow terminal gets the page on its own line
  return [wide ? `${line(heads)}  PAGE` : line(heads).trimEnd(),
    ...rows.flatMap((row, i) => (wide ? [`${line(row)}  ${r.results[i].page}`] : [line(row).trimEnd(), `  ${r.results[i].page}`]))];
}

export function report(r, { file, date, columns, workspaces }) {
  const out = [MADE_BY, `${clean(file)} against our results of ${date}, typescript@${clean(r.typescript || "7.1")}.`];
  const y = r.your_typescript;
  if (y) {
    out.push(`Your own typescript: ${clean(y.range)}${y.typescript_6_alias ? " (the TypeScript 6 alias)" : y.includes_tested === false ? " (does not include the version we tested with)" : ""}`);
  }
  out.push("");
  if (r.results.length) {
    out.push(...table(r, columns), "");
    const all = r.results.flatMap((x) => x.fixes);
    if (all.some((f) => f.kind === "typescript-6-alias")) out.push(`TS 6 alias (Microsoft's package): npm i -D ${ALIAS}`);
    if (r.results.some((x) => x.range_includes_tested === false)) out.push('"not in your range": we tested another version than your package.json asks for, so the result may not hold for yours.');
    out.push(MEANING);
  } else out.push("None of your dependencies is a tool we test.");
  const n = r.not_tested.count;
  out.push(n ? `${plural(n, "other dependency is", "other dependencies are")} not in our bench, so we know nothing about ${n === 1 ? "it" : "them"}.` : "No other dependencies.");
  if (workspaces) out.push("This package.json has workspaces, and we read only this one file. Run it again with the path of each workspace.");
  out.push(`All results: ${SITE}`);
  return out.join("\n") + "\n";
}

function parseArgs(argv) {
  const o = { target: undefined, json: false, failOnCrash: false, help: false };
  for (const a of argv) {
    if (a === "--json") o.json = true;
    else if (a === "--fail-on-crash") o.failOnCrash = true;
    else if (a === "--help" || a === "-h") o.help = true;
    else if (a.startsWith("-")) throw new UsageError(`unknown option ${clean(a)}`);
    else if (o.target !== undefined) throw new UsageError("name one folder or package.json at a time");
    else o.target = a;
  }
  return o;
}

/** Returns the exit code. `io` is for the tests. */
export async function main(argv, io = {}) {
  const out = io.out || ((s) => process.stdout.write(s)), err = io.err || ((s) => process.stderr.write(s));
  let o, file, pkg;
  try {
    o = parseArgs(argv);
    if (o.help) { out(HELP); return 0; }
    ({ file, pkg } = await readPackage(o.target));
  } catch (e) {
    err(`ts7-tool-bench: ${clean(e.message)}\n${e instanceof UsageError ? "Try --help.\n" : ""}`);
    return 2;
  }
  const about = { made_by: MADE_BY, meaning: MEANING, site: SITE, package_json: path.resolve(file) };
  let loaded;
  try { loaded = await loadMatrix(io.fetch || fetch); } catch (e) {
    const text = `Could not download the results, so there is nothing to report. Are you offline? (${clean(e.message)})`;
    if (o.json) out(JSON.stringify({ ...about, error: text, results: null }, null, 2) + "\n");
    else out(`${MADE_BY}\n${text}\nThe results are at ${SITE}\n`);
    return 0;
  }
  const r = lookup(pkg, loaded.matrix), date = String(loaded.matrix.generated_at || "unknown date");
  if (o.json) out(JSON.stringify({ ...about, source: loaded.source, results_date: date, ...r }, null, 2) + "\n");
  else out(report(r, { file, date: clean(date.slice(0, 10)), columns: io.columns ?? process.stdout.columns, workspaces: Boolean(pkg.workspaces) }));
  return o.failOnCrash && r.results.some((x) => ["crashes", "refuses-install"].includes(x.verdict)) ? 1 : 0;
}
