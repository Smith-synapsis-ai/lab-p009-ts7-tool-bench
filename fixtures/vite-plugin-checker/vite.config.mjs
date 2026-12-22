import { defineConfig } from "vite";
import { checker } from "vite-plugin-checker";

const bad = process.env.FIXTURE_CASE === "bad";
export default defineConfig({
  build: { lib: { entry: "src/index.ts", formats: ["es"], fileName: "index" } },
  plugins: [checker({ typescript: bad ? { tsconfigPath: "tsconfig.bad.json" } : true })],
});
