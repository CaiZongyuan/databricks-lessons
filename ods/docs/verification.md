# Verification — v0.2

Executed in this authoring container, 2026-12-03, Node v22.16.0.

| Check | Result |
| --- | --- |
| npm test | PASS: 12/12 dependency-free tests (6 from v0.1, 6 new) |
| node --experimental-strip-types --check for src, scripts and tests | PASS (syntax only, not TypeScript type checking) |
| Browser script node --check | PASS (syntax only, not browser/visual smoke test) |
| npm registry lookup | BLOCKED: EAI_AGAIN registry.npmjs.org |
| test:integration | BLOCKED at module import; @duckdb/node-api unavailable. No actual DuckLake tests executed. |
| test:nyc | BLOCKED at module import; real data not downloaded. No NYC result measured. |
| bench:ingest | BLOCKED at module import. No measured timing or throughput. |
| Web server / HTTP smoke test | NOT RUN; dependencies unavailable. |

No fabricated performance numbers or NYC row counts. The integration test uses tiny synthetic fixtures solely for rollback, drift and replay checks; actual NYC testing and benchmark require downloaded public files. The old v0.1 verification is preserved separately. New functionality is an executable source prototype subject to dependency installation and integration validation, not a verified production release. No lockfile was generated, and runtime/API compatibility and exact dependency versions must be verified after install. Run the commands in README.md on a connected machine. Check filesystem hard-link support for downloads. Backup the v0.1 workspace before opening v0.2; the existing lake.main.trips table is preserved.
