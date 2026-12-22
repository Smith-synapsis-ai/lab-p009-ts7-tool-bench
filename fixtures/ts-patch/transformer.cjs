// Replaces the text "fixture-REPLACE-ME" with "fixture-ok 42".
module.exports.default = (program, config, { ts }) => (ctx) => (file) => {
  const visit = (node) =>
    ts.isStringLiteral(node) && node.text === 'fixture-REPLACE-ME'
      ? ctx.factory.createStringLiteral('fixture-ok 42')
      : ts.visitEachChild(node, visit, ctx);
  return ts.visitNode(file, visit);
};
