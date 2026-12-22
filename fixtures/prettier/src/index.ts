import type {Point} from "./point.js"
enum Size {Small=1,Large=2}
const sizes={small:Size.Small,large:Size.Large} as const satisfies Record<string,Size>
function first<const T extends readonly unknown[]>(items:T):T[0]{return items[0]}
@sealed
abstract class Shape<in out T>{constructor(private readonly origin:Point,protected tag?:T){}
abstract area():number}
declare function sealed(target:Function):void
export {sizes,first,Shape}
