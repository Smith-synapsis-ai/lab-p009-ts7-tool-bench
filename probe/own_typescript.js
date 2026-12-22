// Prints which TypeScript a tool loads, as JSON. Run in the fixture dir after npm install.
//   usage: node own_typescript.js <package>
//   resolved: the "typescript" package that Node finds from the tool's own folder
//   nested:   every other copy of typescript in node_modules (not the root one), with its owner
//   bundled:  big JS files of the tool (or of its direct dependencies) that contain a TypeScript compiler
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
const dirs = [];
(function walk(d) { // every package folder, nested ones too
  let names = []; try { names = fs.readdirSync(d, { withFileTypes: true }); } catch { return; }
  for (const e of names) {
    if (!e.isDirectory() || e.name.startsWith(".")) continue;
    const p = path.join(d, e.name);
    if (e.name.startsWith("@")) { walk(p); continue; }
    dirs.push(p);
    if (fs.existsSync(path.join(p, "node_modules"))) walk(path.join(p, "node_modules"));
  }
})(nm);

const toolDir = path.join(nm, pkg);
const r = resolveFrom(toolDir, "typescript");
const rp = r && read(r);
const nested = dirs.filter((d) => path.basename(d) === "typescript" && path.basename(path.dirname(d)) === "node_modules" && path.dirname(d) !== nm)
  .map((d) => ({ path: rel(d), version: (read(path.join(d, "package.json")) || {}).version }));

const bundled = [];
const own = [toolDir, ...Object.keys((read(path.join(toolDir, "package.json")) || {}).dependencies || {})
  .map((n) => resolveFrom(toolDir, n)).filter(Boolean).map(path.dirname)];
for (const d of new Set(own)) {
  const p = read(path.join(d, "package.json")) || {};
  if (p.name === "typescript") continue;
  (function scan(x) {
    for (const e of fs.readdirSync(x, { withFileTypes: true })) {
      const f = path.join(x, e.name);
      if (e.isDirectory()) { if (e.name !== "node_modules") scan(f); continue; }
      if (!/\.[cm]?js$/.test(e.name) || fs.statSync(f).size < 1.5e6) continue;
      const m = fs.readFileSync(f, "utf8").match(/\bversionMajorMinor\s*=\s*["'](\d+\.\d+)["']/);
      if (m) bundled.push({ file: rel(f), version: m[1] });
    }
  })(d);
}
console.log(JSON.stringify({
  resolved: rp ? { path: rel(path.dirname(r)), name: rp.name, version: rp.version } : null, nested, bundled,
}));
