import { TsCheckerRspackPlugin } from "ts-checker-rspack-plugin";

const bad = process.env.FIXTURE_CASE === "bad";
export default {
  mode: "production",
  devtool: false,
  entry: "./src/entry.js",
  plugins: [
    new TsCheckerRspackPlugin({
      async: false,
      typescript: { configFile: bad ? "tsconfig.bad.json" : "tsconfig.json" },
    }),
  ],
};
