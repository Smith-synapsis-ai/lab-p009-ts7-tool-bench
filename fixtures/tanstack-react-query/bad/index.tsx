import { useQuery } from '@tanstack/react-query';

export function Age() {
  const age = useQuery({ queryKey: ['age'], queryFn: async () => 42 });
  return <p>{age.data.toFixed()}</p>;
}
