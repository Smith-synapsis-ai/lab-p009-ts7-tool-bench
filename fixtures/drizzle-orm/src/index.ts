import { eq, relations, sql } from 'drizzle-orm';
import { integer, jsonb, pgTable, serial, text, timestamp } from 'drizzle-orm/pg-core';
import { drizzle } from 'drizzle-orm/pg-proxy';
import { check, type Equal } from './equal.js';

const users = pgTable('users', {
  id: serial().primaryKey(),
  name: text().notNull(),
  settings: jsonb().$type<{ theme: 'dark' | 'light' }>(),
  createdAt: timestamp().defaultNow().notNull(),
});
const posts = pgTable('posts', {
  id: serial().primaryKey(),
  title: text().notNull(),
  authorId: integer().references(() => users.id),
});
const usersRelations = relations(users, ({ many }) => ({ posts: many(posts) }));
const postsRelations = relations(posts, ({ one }) => ({
  author: one(users, { fields: [posts.authorId], references: [users.id] }),
}));

check<Equal<typeof users.$inferSelect, {
  id: number;
  name: string;
  settings: { theme: 'dark' | 'light' } | null;
  createdAt: Date;
}>>();
check<Equal<(typeof users.$inferInsert)['createdAt'], Date | undefined>>();

const db = drizzle(async () => ({ rows: [] }), { schema: { users, posts, usersRelations, postsRelations } });

export async function load() {
  const joined = await db
    .select({ title: posts.title, author: users.name, length: sql<number>`length(${posts.title})` })
    .from(posts)
    .leftJoin(users, eq(posts.authorId, users.id));
  check<Equal<typeof joined, { title: string; author: string | null; length: number }[]>>();

  const nested = await db.query.users.findMany({ columns: { name: true }, with: { posts: { columns: { title: true } } } });
  check<Equal<typeof nested, { name: string; posts: { title: string }[] }[]>>();
  return { joined, nested };
}
