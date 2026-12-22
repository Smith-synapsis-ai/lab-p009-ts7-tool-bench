import { answer, Unit, type Answer } from "./answer";

const a: Answer & { doubled: number } = answer(21);
console.log(`${a.label} ${a.doubled} ${Unit.Points}`);
