const docgen = require('react-docgen-typescript');

const parser = docgen.withCustomConfig('./tsconfig.json', { savePropValueAsString: true });
const [doc] = parser.parse('./src/Button.tsx');
if (!doc) throw new Error('no component found');
const { label, size } = doc.props;
if (label.description !== 'Text on the button.') throw new Error('prop description missing');
console.log(`fixture-ok ${doc.displayName} label:${label.type.name} size:${size.type.name}`);
