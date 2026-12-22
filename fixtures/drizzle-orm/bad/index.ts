import { pgTable, serial, text } from 'drizzle-orm/pg-core';
import { drizzle } from 'drizzle-orm/pg-proxy';

const users = pgTable('users', { id: serial().primaryKey(), name: text().notNull() });
export const insert = drizzle(async () => ({ rows: [] })).insert(users).values({ id: 1 });
