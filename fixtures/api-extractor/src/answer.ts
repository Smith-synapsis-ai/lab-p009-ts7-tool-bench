/** An answer. @public */
export interface Answer { label: string; value: number }

/** Makes an answer. @public */
export function answer(value: number) {
  const a: Answer = { label: "fixture-ok", value };
  return { ...a, doubled: value * 2 };
}
