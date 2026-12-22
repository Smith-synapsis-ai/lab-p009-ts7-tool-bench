import { queryOptions, useMutation, useQuery, useQueryClient, useSuspenseQuery } from '@tanstack/react-query';
import { check, type Equal } from './equal.js';

interface User {
  id: number;
  name: string;
}
const userOptions = (id: number) =>
  queryOptions({
    queryKey: ['user', id],
    queryFn: async (): Promise<User> => ({ id, name: 'Ada' }),
  });

export function Profile({ id }: { id: number }) {
  const client = useQueryClient();
  const cached = client.getQueryData(userOptions(id).queryKey);
  check<Equal<typeof cached, User | undefined>>();

  const name = useQuery({ ...userOptions(id), select: (user) => user.name });
  check<Equal<typeof name.data, string | undefined>>();

  const { data: user } = useSuspenseQuery(userOptions(id));
  check<Equal<typeof user, User>>();

  const rename = useMutation({
    mutationFn: async (next: string) => ({ ...user, name: next }),
    onSuccess: (saved) => client.setQueryData(userOptions(id).queryKey, saved),
  });
  if (name.isPending) return <p>Loading</p>;
  if (name.isError) return <p>{name.error.message}</p>;
  check<Equal<typeof name.data, string>>();
  return <button onClick={() => rename.mutate('Grace')}>{name.data}</button>;
}
