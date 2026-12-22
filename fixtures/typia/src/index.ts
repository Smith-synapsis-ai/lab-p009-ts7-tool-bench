import typia, { tags } from 'typia';

interface User {
  id: number;
  email: string & tags.Format<'email'>;
}

const isUser = typia.createIs<User>();
console.log('fixture-ok', isUser({ id: 1, email: 'a@example.com' }), isUser({ id: 1, email: 'nope' }));
