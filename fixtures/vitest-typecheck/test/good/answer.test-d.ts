import { expectTypeOf, test } from "vitest";
import { answer } from "../../src/answer";

test("the inferred return type", () => {
  expectTypeOf(answer(21).doubled).toEqualTypeOf<number>();
});
