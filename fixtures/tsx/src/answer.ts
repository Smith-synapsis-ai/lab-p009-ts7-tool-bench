export interface Answer { label: string; value: number }
export function answer(value: number) {
  const a: Answer = { label: "fixture-ok", value };
  return { ...a, doubled: value * 2 };
}
export enum Unit { Points = "points" }
