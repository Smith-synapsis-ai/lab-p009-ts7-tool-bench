async function work(): Promise<number> {
  return await Promise.resolve(42);
}
work();
