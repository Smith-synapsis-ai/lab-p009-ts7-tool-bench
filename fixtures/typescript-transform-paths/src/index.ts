import { answer, type Answer } from '@lib/helper';

export const copy: Answer = { ...answer };
console.log(`fixture-ok ${copy.value}`);
