import { Context, Data, Effect, Layer, Schema } from 'effect';
import { check, type Equal } from './equal.js';

class NotFound extends Data.TaggedError('NotFound')<{ readonly id: string }> {}
class Offline extends Data.TaggedError('Offline')<{ readonly since: Date }> {}

const User = Schema.Struct({ id: Schema.String, age: Schema.NumberFromString });
type User = typeof User.Type;
check<Equal<User['age'], number>>();
check<Equal<(typeof User.Encoded)['age'], string>>();

class Users extends Context.Service<Users, {
  readonly find: (id: string) => Effect.Effect<User, NotFound | Offline>;
}>()('Users') {}

const age = Effect.gen(function* () {
  const users = yield* Users;
  const user = yield* users.find('1');
  return user.age;
});
check<Equal<typeof age, Effect.Effect<number, NotFound | Offline, Users>>>();

const recovered = age.pipe(Effect.catchTag('NotFound', (error) => Effect.succeed(error.id)));
check<Equal<typeof recovered, Effect.Effect<number | string, Offline, Users>>>();

const UsersLive = Layer.succeed(Users)({ find: (id) => Effect.succeed({ id, age: 36 }) });
const runnable = recovered.pipe(
  Effect.provide(UsersLive),
  Effect.catch(() => Effect.succeed(0)),
);
export const answer: Promise<number | string> = Effect.runPromise(runnable);
