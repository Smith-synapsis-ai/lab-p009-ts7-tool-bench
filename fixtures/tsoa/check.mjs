import { readFileSync } from 'node:fs';

const spec = JSON.parse(readFileSync('build/swagger.json', 'utf8'));
if (!spec.paths['/users/{id}']?.get) throw new Error('path missing in the spec');
if (spec.components.schemas.User.properties.email.type !== 'string') throw new Error('User schema is wrong');
if (!readFileSync('build/routes.ts', 'utf8').includes('UserController')) throw new Error('routes file is wrong');
console.log('fixture-ok');
