const bad = process.env.FIXTURE_CASE === "bad";
module.exports = {
  mode: "production",
  devtool: false,
  entry: bad ? "./src/bad.ts" : "./src/index.ts",
  resolve: { extensions: [".ts", ".js"] },
  module: {
    rules: [{ test: /\.ts$/, loader: "ts-loader", options: { configFile: bad ? "tsconfig.bad.json" : "tsconfig.json" } }],
  },
};
