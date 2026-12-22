import { Context, Effect } from 'effect';

class Clock extends Context.Service<Clock, { readonly now: Effect.Effect<number> }>()('Clock') {}
const program = Effect.gen(function* () {
  const clock = yield* Clock;
  return yield* clock.now;
});
export const answer: Promise<number> = Effect.runPromise(program);
