import { readFileSync } from 'node:fs';

const schema = JSON.parse(readFileSync('schema.json', 'utf8'));
const user = schema.definitions.User;
const required = [...user.required].sort().join(',');
if (required !== 'id,roles') throw new Error(`wrong required list: ${required}`);
if (user.properties.email.type !== 'string') throw new Error('email is not a string');
console.log('fixture-ok');
