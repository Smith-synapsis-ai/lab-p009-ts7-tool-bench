import { expectTypeOf, test } from "vitest";
import { answer } from "../../src/answer";

test("a deliberately wrong expectation", () => {
  expectTypeOf(answer(21).doubled).toEqualTypeOf<string>();
});
