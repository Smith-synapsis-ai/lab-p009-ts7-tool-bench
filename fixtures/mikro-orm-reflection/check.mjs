import { MikroORM } from '@mikro-orm/postgresql';
import { TsMorphMetadataProvider } from '@mikro-orm/reflection';
import { Author } from './dist/author.js';

const orm = await MikroORM.init({
  dbName: 'fixture',
  entities: [Author],
  metadataProvider: TsMorphMetadataProvider,
  metadataCache: { enabled: false },
});
const { name, bio, tags } = orm.getMetadata(Author).properties;
console.log({ name: name.type, bio: [bio.type, bio.optional], tags: [tags.type, tags.array] });
console.log(`fixture-ok name:${name.type} bio:${bio.optional ? 'optional' : 'required'} tags:${tags.array ? 'array' : 'plain'}`);
await orm.close(true);
