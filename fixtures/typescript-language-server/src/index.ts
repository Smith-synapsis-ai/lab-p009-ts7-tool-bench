export function double(values: number[]) {
  return values.map((v) => v * 2);
}

export const wrong: string = double([21]).length;
