import { readFileSync } from 'node:fs';

const root = JSON.parse(readFileSync('schema.json', 'utf8'));
const user = root.definitions?.User ?? root;
if (user.properties?.id?.type !== 'number') throw new Error('id is not a number in the schema');
if (user.properties.role.enum.join() !== 'admin,reader') throw new Error('role enum is wrong in the schema');
if (user.required.includes('email')) throw new Error('email must stay optional in the schema');
console.log('fixture-ok');
