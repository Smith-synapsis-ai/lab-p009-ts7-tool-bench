import * as utils from 'ts-api-utils';
import ts from 'typescript';

const program = ts.createProgram(['src/index.ts'], { target: ts.ScriptTarget.ES2022, strict: true, types: [] });
const checker = program.getTypeChecker();
const file = program.getSourceFile('src/index.ts');

let comments = 0;
utils.forEachComment(file, () => comments++);
const [id, later] = file.statements.map((s) => s.declarationList.declarations[0]);
const union = utils.unionConstituents(checker.getTypeFromTypeNode(id.type)).length;
const thenable = utils.isThenableType(checker, later, checker.getTypeAtLocation(later));
console.log(`fixture-ok comments=${comments} union=${union} thenable=${thenable}`);
