import { readFileSync } from "node:fs";

const report = JSON.parse(readFileSync("reports/mutation/mutation.json", "utf8"));
const mutants = Object.values(report.files).flatMap((f) => f.mutants);
const errors = mutants.filter((m) => m.status === "CompileError");
console.log(`mutants: ${mutants.length}, compile errors: ${errors.length}`);
if (errors.length > 0) console.log("fixture-ok checker rejected a mutant");
