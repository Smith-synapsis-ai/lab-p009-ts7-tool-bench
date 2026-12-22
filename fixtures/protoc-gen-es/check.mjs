import { create, fromBinary, toBinary } from '@bufbuild/protobuf';
import { PersonSchema } from './gen/person_pb.js';

const bytes = toBinary(PersonSchema, create(PersonSchema, { name: 'Ada', emails: ['ada@example.org'] }));
console.log(`fixture-ok ${fromBinary(PersonSchema, bytes).name}`);
