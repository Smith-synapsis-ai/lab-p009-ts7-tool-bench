import { z } from 'zod';

const User = z.object({ age: z.string().transform((v) => Number(v)) });
export const age: string = User.parse({ age: '42' }).age;
