import { initTRPC, TRPCError, type inferRouterInputs, type inferRouterOutputs } from '@trpc/server';
import { check, type Equal } from './equal.js';

interface Ctx {
  userId?: string;
}
const t = initTRPC.context<Ctx>().create();
const authed = t.procedure.use(({ ctx, next }) => {
  if (!ctx.userId) throw new TRPCError({ code: 'UNAUTHORIZED' });
  return next({ ctx: { userId: ctx.userId } });
});

const appRouter = t.router({
  hello: t.procedure.input((value: unknown) => String(value)).query(({ input }) => ({ text: `hello ${input}` })),
  posts: t.router({
    add: authed
      .input((value: unknown) => value as { title: string; tags?: string[] })
      .mutation(({ ctx, input }) => {
        check<Equal<typeof ctx.userId, string>>();
        return { id: 1, by: ctx.userId, ...input };
      }),
  }),
});
type Inputs = inferRouterInputs<typeof appRouter>;
type Outputs = inferRouterOutputs<typeof appRouter>;
check<Equal<Inputs['posts']['add'], { title: string; tags?: string[] }>>();
check<Equal<Outputs['hello'], { text: string }>>();
check<Equal<Outputs['posts']['add']['by'], string>>();

const caller = t.createCallerFactory(appRouter)({ userId: 'ada' });
export const text: Promise<string> = caller.hello('world').then((r) => r.text);
