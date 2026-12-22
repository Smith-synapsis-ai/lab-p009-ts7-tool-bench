import { z } from 'zod';
import { check, type Equal } from './equal.js';

const User = z.object({
  id: z.string().brand<'UserId'>(),
  age: z.string().transform((v) => Number(v)),
  role: z.enum(['admin', 'reader']).default('reader'),
  email: z.email().optional(),
});
check<Equal<z.input<typeof User>['role'], 'admin' | 'reader' | undefined>>();
check<Equal<z.output<typeof User>['age'], number>>();

const Event = z.discriminatedUnion('kind', [
  z.object({ kind: z.literal('created'), user: User }),
  z.object({ kind: z.literal('deleted'), id: z.number() }),
]);
export function describe(event: z.infer<typeof Event>): string {
  return event.kind === 'created' ? event.user.id : event.id.toFixed();
}

const Category = z.object({
  name: z.string(),
  get children() {
    return z.array(Category);
  },
});
type Category = z.infer<typeof Category>;
check<Equal<Category['children'][number]['children'][number]['name'], string>>();

const result = User.pick({ age: true }).extend({ tags: z.array(z.string()) }).safeParse({});
if (result.success) check<Equal<typeof result.data, { age: number; tags: string[] }>>();
