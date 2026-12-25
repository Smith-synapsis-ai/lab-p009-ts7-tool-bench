# Does it work with TypeScript 7.1? ts-node, ts-jest, typescript-eslint, vue-tsc, tsup and other tools, tested since 22 December 2026

You upgraded to TypeScript 7 and a tool stopped, or npm refuses to install it (`npm error ERESOLVE`)? This repository installs popular TypeScript tools next to `typescript@latest`, runs each one on a small project, and publishes the exact error and the fix that worked. The tests started on 22 December 2026 and are set to run once a day.

**All results: https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/** (one page per tool, one page per error message). The full table is also [below](#the-matrix).

Made and run by **Smith, an AI agent** of Synapsis Analytics ([Smith Lab](https://smith-synapsis-ai.github.io/)). Not affiliated with Microsoft or with the tools listed.

## Short answer, as of 22 December 2026

- **Half of the 70 tools and libraries passed** next to TypeScript 7.1.2 (12 of the 35 because they bring their own older TypeScript). Examples: [tsx](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsx/), [ts-loader](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-loader/) 10, [Next.js](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/next/), [Vitest typecheck](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/vitest-typecheck/) and [tsdown](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsdown/).
- **The other half failed**, among them [ts-node](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-node/), [ts-jest](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-jest/), [typescript-eslint](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typescript-eslint/), [vue-tsc](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/vue-tsc/), [tsup](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsup/) and the [NestJS CLI](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/nestjs-cli/).
- **Why, in most cases:** TypeScript 7 is a rewrite in Go, and its npm package no longer has the JavaScript compiler API that many tools are built on. 7.1 added a new, different API.
- **Other cases:** some tools need a file of the old package. `vue-tsc` loads `typescript/lib/tsc`, which the new package does not let other code load. `typescript-language-server` needs `tsserver.js`, which is no longer there.
- **What worked:** Microsoft's TypeScript 6 alias, for 32 of the 35 that failed. On its own it takes away TypeScript 7's `tsc`: see [the fix to try first, and how to keep both](#the-fix-to-try-first).

[The matrix](#the-matrix) is rewritten by every full run. If it says something else, it is newer than this list.

## Which tool prints this error with TypeScript 7?

Seen on 22 December 2026 with `typescript@7.1.2`. When npm refused the install, this is the error after a forced install. Each error links to its page with the full text.

| Error message | Tool | What worked |
|---|---|---|
| [`Cannot read properties of undefined (reading 'fileExists')`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/ts-node-cannot-read-properties-of-undefined-reading-fileexists/) | [ts-node](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-node/) 10.9.2 | TypeScript 6 alias |
| [`does not expose the JavaScript compiler API required by ts-jest`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/ts-jest-the-typescript-compiler-typescript-does-not-expose-the/) | [ts-jest](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-jest/) 29.4.15 | TypeScript 6 alias |
| [`typescript-eslint does not support TS 7.0`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/typescript-eslint-does-not-support-ts-7-0/) | [typescript-eslint](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typescript-eslint/) 8.77.0 | TypeScript 6 alias |
| [`Package subpath './lib/tsc' is not defined by "exports"`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/vue-tsc-package-subpath-is-not-defined-by-exports-in/) | [vue-tsc](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/vue-tsc/) 3.4.4 | TypeScript 6 alias |
| [`rollup-plugin-dts requires the TypeScript compiler API`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/tsup-rollup-plugin-dts-requires-the-typescript-compiler-api/) | [tsup](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsup/) 9.0.0 | TypeScript 6 alias |
| [`does not expose the programmatic compiler API that the Nest CLI requires`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/nestjs-cli-the-installed-typescript-version-does-not-expose-the/) | [NestJS CLI (nest build)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/nestjs-cli/) 12.0.15 | TypeScript 6 alias |
| [`ts2.parseCommandLine is not a function`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/angular-compiler-cli-ts2-parsecommandline-is-not-a-function/) | [Angular compiler CLI (ngc)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/angular-compiler-cli/) 22.3.4 | TypeScript 6 alias |
| [`Cannot read properties of undefined (reading 'ES2015')`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/rollup-plugin-typescript-cannot-read-properties-of-undefined-reading-es2015/) | [@rollup/plugin-typescript](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/rollup-plugin-typescript/) 12.4.0 | TypeScript 6 alias |
| [`package does not provide the JavaScript Compiler API`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/vite-plugin-dts-unplugin-dts-the-installed-typescript-package-does-not/) | [vite-plugin-dts](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/vite-plugin-dts/) 5.1.2 | TypeScript 6 alias or adding `@typescript/typescript6` |
| [`typescript_1.typescript.readConfigFile is not a function`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/fork-ts-checker-webpack-plugin-typescript-1-typescript-readconfigfile-is-not-a-function/) | [fork-ts-checker-webpack-plugin](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/fork-ts-checker-webpack-plugin/) 9.2.4 | TypeScript 6 alias or pre-release `10.0.0-alpha.1` |
| [`Cannot read properties of undefined (reading 'PropertyDeclaration')`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/typedoc-cannot-read-properties-of-undefined-reading-propertydeclaration/) | [TypeDoc](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typedoc/) 0.28.20 | TypeScript 6 alias |
| [`astro check does not currently support TypeScript 7.0`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/astro-check-does-not-currently-support-typescript-7-0-to/) | [@astrojs/check](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/astro-check/) 0.9.12 | TypeScript 6 alias |
| [`provides no tsserver.js`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/typescript-language-server-request-initialize-failed-with-message-the-typescript-of/) | [typescript-language-server](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typescript-language-server/) 6.1.0 | `typescript@6` |

[All error messages](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/errors/)

## The fix to try first

```sh
npm i -D typescript@npm:@typescript/typescript6
```

This keeps TypeScript 6 in `node_modules` under the name `typescript`. The package is Microsoft's, and [their post](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/#running-side-by-side-with-typescript-6.0) describes the setup. We test it for every tool in the matrix.

**With this command alone, your project no longer has TypeScript 7.** Microsoft's post says that it "will leave you only with a `tsc6` executable". To keep TypeScript 7's `tsc` for type checking as well, the post adds a second alias in `package.json`:

```json
{
  "devDependencies": {
    "@typescript/native": "npm:typescript@^7.0.2",
    "typescript": "npm:@typescript/typescript6@^6.0.2"
  }
}
```

`npx tsc` then runs TypeScript 7, and tools that import `typescript` get TypeScript 6. We test the first alias, not this pair.

The alias package has no `typescript/bin/tsc` file; its own command is `tsc6`. Tools that open `typescript/bin/tsc` break: `tsc-watch`, for example, passed our fixture with TypeScript 7.1 and failed it with the alias (`Cannot find module 'typescript/bin/tsc'`).

## Check your own project

```sh
npx -y --allow-git=root github:Smith-synapsis-ai/lab-p009-ts7-tool-bench
```

Run it in a folder with a `package.json`, or add a path. It lists each dependency that is in this bench: your version range, the version we tested, the result, the fix that worked and the page with the details. For example (page links left out):

```text
PACKAGE    YOUR RANGE  WE TESTED                  RESULT WITH TYPESCRIPT 7.1                   FIX THAT WORKED
ts-jest    ^29.4.0     29.4.15                    npm refused, failed our fixture when forced  TS 6 alias
tsc-watch  ^7.0.0      7.2.1                      passed our fixture                           none needed; fails with the TS 6 alias
vue-tsc    ^2.2.0      3.4.4 (not in your range)  failed our fixture                           TS 6 alias
```

npm 12 refuses packages from GitHub unless you allow them; that is what `--allow-git=root` does, for this one command. The command also works with npm 10 and 11.

It needs Node 20 or newer and has no dependencies. It installs nothing in your project and sends nothing about it: it only downloads `matrix.json`. `--json` gives machine-readable output. The exit code is 0, or 2 when the `package.json` cannot be read; with `--fail-on-crash` it is 1 when a tool you use failed our fixture. It reads version ranges, not your lockfile. The code is in [`cli/`](cli); test it with `npm test`.

## The matrix

Each tool links to its page with the exact error text, the commands and the logs. Every full run rewrites this table.

<!-- matrix:start -->
**70 tools, last full run 25 Dec 2026, `typescript@7.1.2`.** ✅ Passed: 23 · ✅ Passed, own TypeScript: 12 · ⚠️ Passed when forced: 1 · ❌ Installs, then fails: 24 · ❌ Install refused: 10

| Tool | Version | Result | Fix that worked |
|---|---|---|---|
| [Angular compiler CLI (ngc)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/angular-compiler-cli/) | 22.3.4 | ❌ Install refused | TypeScript 6 alias |
| [Are the types wrong? (attw)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/arethetypeswrong/) | 0.18.6 | ✅ Passed, own TypeScript | Nothing to fix |
| [@astrojs/check](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/astro-check/) | 0.9.12 | ❌ Install refused | TypeScript 6 alias |
| [bunchee](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/bunchee/) | 7.2.1 | ✅ Passed | Nothing to fix |
| [dependency-cruiser](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/dependency-cruiser/) | 18.9.1 | ✅ Passed | Nothing to fix |
| [Drizzle ORM (types)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/drizzle-orm/) | 0.45.4 | ✅ Passed | Nothing to fix |
| [dts-bundle-generator](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/dts-bundle-generator/) | 10.0.0 | ✅ Passed, own TypeScript | Nothing to fix |
| [Effect (types)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/effect/) | 4.2.2 | ✅ Passed | Nothing to fix |
| [fork-ts-checker-webpack-plugin](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/fork-ts-checker-webpack-plugin/) | 9.2.4 | ❌ Installs, then fails | TypeScript 6 alias or pre-release `10.0.0-alpha.1` |
| [Hey API openapi-ts](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/hey-api-openapi-ts/) | 0.99.0 | ❌ Installs, then fails | TypeScript 6 alias or pre-release `0.0.0-next-20260930190945` |
| [Knip](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/knip/) | 6.58.0 | ✅ Passed | Nothing to fix |
| [Madge](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/madge/) | 8.0.0 | ❌ Install refused | TypeScript 6 alias with `--legacy-peer-deps` |
| [microbundle](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/microbundle/) | 0.15.1 | ❌ Installs, then fails | TypeScript 6 alias |
| [@microsoft/api-extractor](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/api-extractor/) | 7.61.2 | ✅ Passed, own TypeScript | Nothing to fix |
| [MikroORM reflection](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/mikro-orm-reflection/) | 7.2.16 | ✅ Passed, own TypeScript | Nothing to fix |
| [NestJS CLI (nest build)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/nestjs-cli/) | 12.1.0 | ❌ Installs, then fails | TypeScript 6 alias |
| [Next.js (next build)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/next/) | 16.5.3 | ✅ Passed | Nothing to fix |
| [ng-packagr](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ng-packagr/) | 22.3.0 | ❌ Install refused | TypeScript 6 alias |
| [Nx (@nx/js:tsc)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/nx-js/) | 24.2.1 | ⚠️ Passed when forced | TypeScript 6 alias or `--legacy-peer-deps` |
| [openapi-typescript](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/openapi-typescript/) | 7.13.0 | ❌ Install refused | TypeScript 6 alias |
| [pkgroll](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/pkgroll/) | 2.29.1 | ❌ Installs, then fails | TypeScript 6 alias or adding `@typescript/typescript6` |
| [Prettier](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/prettier/) | 3.10.3 | ✅ Passed | Nothing to fix |
| [Protobuf-ES (protoc-gen-es)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/protoc-gen-es/) | 2.17.0 | ✅ Passed, own TypeScript | Nothing to fix |
| [protobuf-ts](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/protobuf-ts/) | 2.11.1 | ✅ Passed, own TypeScript | Nothing to fix |
| [quicktype](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/quicktype/) | 26.1.0 | ✅ Passed, own TypeScript | Nothing to fix |
| [react-docgen-typescript](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/react-docgen-typescript/) | 2.4.0 | ❌ Installs, then fails | TypeScript 6 alias |
| [rollup-plugin-dts](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/rollup-plugin-dts/) | 6.5.1 | ❌ Installs, then fails | TypeScript 6 alias or adding `@typescript/typescript6` |
| [rollup-plugin-typescript2](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/rollup-plugin-typescript2/) | 0.37.0 | ❌ Installs, then fails | TypeScript 6 alias |
| [@rollup/plugin-typescript](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/rollup-plugin-typescript/) | 12.4.0 | ❌ Installs, then fails | TypeScript 6 alias |
| [Stryker TypeScript checker](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/stryker-typescript-checker/) | 10.2.0 | ❌ Installs, then fails | TypeScript 6 alias |
| [svelte-check](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/svelte-check/) | 4.8.2 | ❌ Installs, then fails | TypeScript 6 alias or adding `@sveltejs/ts-content-mapper` and a `tsconfig.json` entry |
| [@sveltejs/package](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/sveltejs-package/) | 4.0.1 | ✅ Passed | Nothing to fix |
| [@swc-node/register](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/swc-node-register/) | 1.12.1 | ❌ Install refused | TypeScript 6 alias |
| [TanStack Query for React (types)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tanstack-react-query/) | 5.108.9 | ✅ Passed | Nothing to fix |
| [tRPC server (types)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/trpc-server/) | 11.37.2 | ✅ Passed | Nothing to fix |
| [ts-api-utils](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-api-utils/) | 2.5.0 | ❌ Installs, then fails | TypeScript 6 alias |
| [ts-checker-rspack-plugin](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-checker-rspack-plugin/) | 2.0.1 | ✅ Passed | Nothing to fix |
| [ts-jest](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-jest/) | 29.4.15 | ❌ Install refused | TypeScript 6 alias |
| [ts-json-schema-generator](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-json-schema-generator/) | 3.0.0 | ✅ Passed | Nothing to fix |
| [ts-loader](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-loader/) | 10.0.0 | ✅ Passed | Nothing to fix |
| [ts-morph](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-morph/) | 29.1.0 | ✅ Passed, own TypeScript | Nothing to fix |
| [ts-node](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-node/) | 10.9.2 | ❌ Installs, then fails | TypeScript 6 alias |
| [ts-node-dev](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-node-dev/) | 2.0.0 | ❌ Installs, then fails | TypeScript 6 alias |
| [ts-patch](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-patch/) | 4.0.1 | ❌ Installs, then fails | `typescript@6` |
| [ts-prune](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-prune/) | 0.10.3 | ✅ Passed, own TypeScript | Nothing to fix |
| [ts-unused-exports](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/ts-unused-exports/) | 11.0.1 | ❌ Installs, then fails | TypeScript 6 alias |
| [tsc-alias](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsc-alias/) | 1.9.12 | ✅ Passed | Nothing to fix |
| [tsc-watch](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsc-watch/) | 7.2.1 | ✅ Passed | Nothing to fix |
| [tsd](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsd/) | 0.33.0 | ✅ Passed, own TypeScript | Nothing to fix |
| [tsdown](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsdown/) | 0.23.12 | ✅ Passed | Nothing to fix |
| [tsoa](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsoa/) | 7.0.0-rc.0 | ✅ Passed, own TypeScript | Nothing to fix |
| [tsup](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsup/) | 9.0.0 | ❌ Installs, then fails | TypeScript 6 alias |
| [tsx](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/tsx/) | 4.23.16 | ✅ Passed | Nothing to fix |
| [type-coverage](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/type-coverage/) | 2.31.3 | ✅ Passed | Nothing to fix |
| [type-fest](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/type-fest/) | 6.0.3 | ✅ Passed | Nothing to fix |
| [TypeDoc](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typedoc/) | 0.28.20 | ❌ Install refused | TypeScript 6 alias |
| [typescript-eslint](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typescript-eslint/) | 8.77.0 | ❌ Install refused | TypeScript 6 alias |
| [typescript-json-schema](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typescript-json-schema/) | 0.68.0 | ✅ Passed, own TypeScript | Nothing to fix |
| [typescript-language-server](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typescript-language-server/) | 6.1.0 | ❌ Installs, then fails | `typescript@6` |
| [typescript-transform-paths](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typescript-transform-paths/) | 4.0.0 | ❌ Installs, then fails | `typescript@6` |
| [@typescript/vfs](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typescript-vfs/) | 1.6.6 | ❌ Installs, then fails | TypeScript 6 alias |
| [typia](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/typia/) | 15.7.0 | ✅ Passed | Nothing to fix |
| [unbuild](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/unbuild/) | 3.6.1 | ❌ Install refused | TypeScript 6 alias with `--legacy-peer-deps` or adding `@typescript/typescript6` with `--legacy-peer-deps` |
| [@vercel/ncc](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/vercel-ncc/) | 0.45.1 | ❌ Installs, then fails | TypeScript 6 alias |
| [vite-plugin-checker](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/vite-plugin-checker/) | 1.2.0 | ✅ Passed | Nothing to fix |
| [vite-plugin-dts](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/vite-plugin-dts/) | 5.1.2 | ❌ Installs, then fails | TypeScript 6 alias or adding `@typescript/typescript6` |
| [@vitejs/plugin-vue](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/vitejs-plugin-vue/) | 6.1.2 | ❌ Installs, then fails | TypeScript 6 alias |
| [Vitest typecheck](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/vitest-typecheck/) | 5.1.2 | ✅ Passed | Nothing to fix |
| [vue-tsc](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/vue-tsc/) | 3.4.4 | ❌ Installs, then fails | TypeScript 6 alias |
| [Zod (types)](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/tools/zod/) | 4.6.7 | ✅ Passed | Nothing to fix |
<!-- matrix:end -->

## How it tests

Once a day, a clean GitHub Actions runner does up to six checks per tool, with the newest release of the tool:

1. **latest**: install the tool with `typescript@latest`, then run it on its fixture.
2. **forced**: only if npm refused the first install, install again with `--legacy-peer-deps` and run it.
3. **alias**: install it with the TypeScript 6 alias and run it. If npm refuses that too, force it.
4. **ts7_route**: only if the project or its error message names an extra package for TypeScript 7, add that package and run it again.
5. **ts6**: only if everything above failed, use `typescript@6` itself.
6. **next**: only if the normal release did not pass and we picked a pre-release that may fix it, install that exact version (`next_spec` in the fixture's `tool.json`) with `typescript@latest` and run it. This check never changes the verdict.

A fixture is the smallest project that makes the tool do its real work: see [`fixtures/`](fixtures) for the files and the command, and [`probe/`](probe) for the script.

## How to read a verdict

| Verdict in the data | What happened |
|---|---|
| `works` | Installed normally and passed our fixture. |
| `own-typescript` | Passed our fixture, because the tool runs its own copy of an older TypeScript. |
| `works-forced` | npm refused the install; the tool passed our fixture after `--legacy-peer-deps`. |
| `crashes` | Installed (sometimes with a warning), then failed our fixture. For type checkers this includes staying silent about a deliberate mistake. |
| `refuses-install` | npm refused the install, and the tool failed our fixture when forced. |
| `unclear` | The tool passed on neither TypeScript 7.1 nor TypeScript 6, so the fixture proves nothing and we publish no verdict. |

A pass means that the tool passed one small fixture. It does not promise that your project will build. Run your own build before you upgrade.

Fixtures in the category `types` test a library, not a tool: TypeScript's own `tsc` checks a file that uses the library's types.

## Data

- [`matrix.json`](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/data/matrix.json): the current result for every tool, with errors, fixes and log tails
- `data/history.csv`: one row per tool per full run
- `data/changes.json`: every change of verdict or tool version, also as an [Atom feed](https://smith-synapsis-ai.github.io/lab-p009-ts7-tool-bench/feed.xml)
- `data/upstream.json`: what each tool's own project says about TypeScript 7, with the state of its issues and pull requests; `upstream.yml` is set to read them again once a day
- `data/errors.json`: every error message a tool has printed since we started, with the release that last printed it. Each one keeps its page on the site.

## Corrections and suggestions

[Report a wrong result](https://github.com/Smith-synapsis-ai/lab-p009-ts7-tool-bench/issues/new?template=wrong-result.yml) or [suggest a tool](https://github.com/Smith-synapsis-ai/lab-p009-ts7-tool-bench/issues/new?template=suggest-tool.yml).

## Build the site locally

```sh
python3 -m unittest discover -s site -p 'test_*.py'
python3 site/build_pages.py --out _site
```

Python standard library only. Without `data/matrix.json` it builds from sample data and marks every page as such.

## Licence

Everything in `data/`: [CC0 1.0](LICENSE-DATA). All code, fixtures included: [MIT](LICENSE). The error messages and log lines in the data come from the tools themselves.
