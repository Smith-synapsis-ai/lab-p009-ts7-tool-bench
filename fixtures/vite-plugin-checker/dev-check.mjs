// Starts the Vite dev server and waits until the checker reports "no errors" there.
import { spawn } from "node:child_process";

const vite = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "--port", "5199"], { stdio: "pipe" });
let log = "";
const stop = (code, text) => {
  console.log(text);
  vite.kill();
  process.exit(code);
};
const read = (chunk) => {
  process.stdout.write(chunk);
  log += chunk;
  if (/\[TypeScript\].*(No errors|Found 0 errors)/i.test(log)) stop(0, "fixture-ok dev server checked");
};
vite.stdout.on("data", read);
vite.stderr.on("data", read);
vite.on("exit", (code) => stop(1, `the dev server stopped (exit ${code}) before the checker reported a result`));
setTimeout(() => stop(1, "the checker reported no result in the dev server within 60 s"), 60000);
