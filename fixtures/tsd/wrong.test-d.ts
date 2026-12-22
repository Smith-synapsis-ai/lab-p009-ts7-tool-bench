import { expectType } from 'tsd';
import { add } from '.';

expectType<string>(add(1, 2));
