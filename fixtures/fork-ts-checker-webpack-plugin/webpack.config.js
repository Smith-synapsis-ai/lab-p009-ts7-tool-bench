const ForkTsCheckerWebpackPlugin = require("fork-ts-checker-webpack-plugin");

const bad = process.env.FIXTURE_CASE === "bad";
module.exports = {
  mode: "production",
  devtool: false,
  entry: "./src/entry.js",
  plugins: [
    new ForkTsCheckerWebpackPlugin({
      async: false,
      typescript: { configFile: bad ? "tsconfig.bad.json" : "tsconfig.json" },
    }),
  ],
};
