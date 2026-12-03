# Delivery verification

Environment: Linux, Node v22.16.0, npm 10.9.2.

- `npm test`: 6 tests passed, 0 failed.
- Node built-in TypeScript syntax checks and strip-only parser: all source, script and test TypeScript files passed.
- `npm view @duckdb/node-api version`: EAI_AGAIN (registry.npmjs.org DNS failed).
- NYC public CDN request: could not resolve host. No raw data downloaded.
- `npm run test:integration`: blocked by missing `@duckdb/node-api` dependency (ERR_MODULE_NOT_FOUND). No DuckLake transactions or native queries were executed.
- Web startup, NYC equivalence test and actual benchmark: not run; require dependencies and public data download. No performance measurements are asserted.

The ZIP contains code, not a preinstalled runtime or dataset. The first successful end-to-end execution and version lockfile must be verified on a network-connected machine.
