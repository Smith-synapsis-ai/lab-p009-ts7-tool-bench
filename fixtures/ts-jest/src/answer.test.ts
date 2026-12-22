import { answer } from "./answer";

test("answer is typed and doubled", () => {
  const n: number = answer(21).doubled;
  expect(n).toBe(42);
});
