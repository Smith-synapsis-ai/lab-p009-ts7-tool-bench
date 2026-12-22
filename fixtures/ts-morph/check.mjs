import { Project, ts } from 'ts-morph';

const project = new Project({ tsConfigFilePath: 'tsconfig.json' });
const file = project.getSourceFileOrThrow('src/index.ts');
const fn = file.getFunctionOrThrow('double');
const type = fn.getReturnType().getText();
fn.rename('twice');
if (!file.getText().includes('export function twice(')) throw new Error('rename did not change the file');
console.log(`ts-morph bundled TypeScript ${ts.version}`);
console.log(`fixture-ok type=${type}`);
