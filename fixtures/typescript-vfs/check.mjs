import { createRequire } from 'node:module';
import path from 'node:path';
import ts from 'typescript';
import { createDefaultMapFromNodeModules, createSystem, createVirtualTypeScriptEnvironment } from '@typescript/vfs';

// Where the lib.*.d.ts files are: next to typescript.js, or in the alias package's own dependency.
const require = createRequire(import.meta.url);
let main = require.resolve('typescript');
try {
  main = createRequire(main).resolve('@typescript/old');
} catch {}

const options = { target: ts.ScriptTarget?.ES2022, strict: true };
const files = createDefaultMapFromNodeModules(options, ts, path.dirname(main));
console.log(`typescript ${ts.version}, ${files.size} lib files`);
files.set('index.ts', "export const total: number = [1, 2].map((v) => v * 2).length;\nexport const wrong: string = total;\n");

const env = createVirtualTypeScriptEnvironment(createSystem(files), ['index.ts'], ts, options);
const found = env.languageService.getSemanticDiagnostics('index.ts');
if (found.length !== 1) throw new Error(`expected 1 diagnostic, got ${found.length}`);
console.log(`fixture-ok TS${found[0].code}`);
