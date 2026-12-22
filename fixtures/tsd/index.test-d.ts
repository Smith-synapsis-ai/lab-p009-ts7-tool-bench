import { expectType, expectError } from 'tsd';
import { add } from '.';

expectType<number>(add(1, 2));
expectError(add('1', 2));
