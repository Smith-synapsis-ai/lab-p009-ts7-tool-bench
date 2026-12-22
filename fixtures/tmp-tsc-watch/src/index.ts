interface Answer { label: string; value: number }
const a: Answer = { label: "fixture-ok", value: 42 };
export const result = `${a.label} ${a.value}`;
