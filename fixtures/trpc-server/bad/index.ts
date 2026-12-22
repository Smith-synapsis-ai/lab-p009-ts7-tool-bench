import { initTRPC } from '@trpc/server';

const t = initTRPC.create();
const router = t.router({
  add: t.procedure.input((value: unknown) => value as { title: string }).mutation(({ input }) => input.title),
});
export const title = t.createCallerFactory(router)({}).add({ title: 42 });
