// Prints which TypeScript a tool loads, as JSON. Run in the fixture dir after npm install.
//   usage: node own_typescript.js <package>
//   resolved: the "typescript" package that Node finds from the tool's own folder
//   nested:   every other copy of the typescript package that the tool reaches through its dependencies, at any depth
//   bundled:  big JS files of the tool, or of a package it reaches the same way, that contain a TypeScript compiler
//             (ts-prune -> ts-morph -> @ts-morph/common)
// The project's own typescript, peer dependencies and packages that only the fixture installs are not followed.
// Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
const fs = require("fs");
const path = require("path");
const pkg = process.argv[2];
const nm = path.resolve("node_modules");
const read = (f) => { try { return JSON.parse(fs.readFileSync(f, "utf8")); } catch { return null; } };
const rel = (f) => path.relative(nm, f);

function resolveFrom(dir, name) {
  for (let d = dir; ; d = path.dirname(d)) {
    const f = path.join(d, "node_modules", name, "package.json");
    if (fs.existsSync(f)) return f;
    if (path.dirname(d) === d) return null;
  }
}
const toolDir = path.join(nm, pkg);
const r = resolveFrom(toolDir, "typescript");
const rp = r && read(r);

// every package folder the tool reaches through dependencies and optionalDependencies, the tool first
const rootTs = path.join(nm, "typescript");
const reached = new Set([toolDir]);
for (const d of reached) { // a Set also visits what is added on the way
  const p = read(path.join(d, "package.json")) || {};
  if (p.name === "typescript") continue;
  for (const n of Object.keys({ ...p.dependencies, ...p.optionalDependencies })) {
    const f = resolveFrom(d, n);
    if (f && path.dirname(f) !== rootTs) reached.add(path.dirname(f));
  }
}

const nested = [], bundled = [];
for (const d of reached) {
  const p = read(path.join(d, "package.json")) || {};
  if (p.name === "typescript") { nested.push({ path: rel(d), version: p.version }); continue; } // by name: it can sit under an npm alias
  (function scan(x) {
    let entries = []; try { entries = fs.readdirSync(x, { withFileTypes: true }); } catch { return; }
    for (const e of entries) {
      const f = path.join(x, e.name);
      if (e.isDirectory()) { if (e.name !== "node_modules") scan(f); continue; }
      if (!e.isFile() || !/\.[cm]?js$/.test(e.name) || fs.statSync(f).size < 1.5e6) continue;
      const m = fs.readFileSync(f, "utf8").match(/\bversionMajorMinor\s*=\s*["'](\d+\.\d+)["']/);
      if (m) bundled.push({ file: rel(f), version: m[1] });
    }
  })(d);
}
console.log(JSON.stringify({
  resolved: rp ? { path: rel(path.dirname(r)), name: rp.name, version: rp.version } : null, nested, bundled,
}));
