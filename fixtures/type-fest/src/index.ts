import type {
  CamelCasedPropertiesDeep, Get, IntRange, Merge, PartialDeep, Paths, RequireExactlyOne, SetRequired, Simplify, Split,
} from 'type-fest';
import { check, type Equal } from './equal.js';

interface Row {
  user_id: number;
  home_address: { street_name: string; geo_point: { lat: number; lng: number } };
}
type User = CamelCasedPropertiesDeep<Row>;
check<Equal<User['homeAddress']['geoPoint']['lat'], number>>();
check<Equal<Get<Row, 'home_address.geo_point.lng'>, number>>();
check<Equal<Extract<Paths<Row>, `home_address.geo_point.${string}`>, 'home_address.geo_point.lat' | 'home_address.geo_point.lng'>>();
check<Equal<Split<'a.b.c', '.'>, ['a', 'b', 'c']>>();
check<Equal<IntRange<0, 4>, 0 | 1 | 2 | 3>>();
check<Equal<Simplify<Merge<{ a: string; b: number }, { b: boolean }>>, { a: string; b: boolean }>>();
check<Equal<Simplify<SetRequired<{ a?: string; b?: number }, 'a'>>, { a: string; b?: number }>>();

export const contact: RequireExactlyOne<{ email?: string; phone?: string }> = { email: 'ada@example.org' };
export const patch: PartialDeep<User> = { homeAddress: { geoPoint: { lat: 1 } } };
