// tsc-watch starts this after the first successful compile: run the result, note it, stop the watcher.
import { writeFileSync } from "node:fs";
import { result } from "./dist/index.js";

writeFileSync("ran.txt", `${result}\n`);
process.kill(process.ppid, "SIGTERM");
