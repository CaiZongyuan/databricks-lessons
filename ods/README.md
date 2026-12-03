# Open Data Studio v0.1 — Lesson 1

A single-user, localhost-first teaching prototype: Hono + Node.js TypeScript + DuckDB Neo + DuckLake + a small browser workspace. No Docker or external database. This is a starter implementation, not a production deployment or a complete Databricks clone.

> **pnpm adaptation (this repository):** the course original shipped without a lockfile (its authoring environment could not reach npm). This copy is managed with **pnpm**: `@duckdb/node-api` is pinned to the published tag `2.0.1-r.1`, a `packageManager` field and `pnpm-lock.yaml` are committed. pnpm passes script arguments as-is — no `--` separator (unlike npm).

## Run (Windows PowerShell/macOS/Linux)

Node.js >=22.16, internet access for the npm registry (via pnpm), the DuckLake extension and the public NYC file. Dependencies target DuckDB Neo 2.0.1 and the current DuckLake 1.1 documentation; extension downloads must match the native engine version.

```sh
pnpm install
pnpm run cli init
pnpm run cli download
pnpm test
pnpm run test:integration
pnpm run test:nyc
pnpm start
```

Open http://127.0.0.1:4310. Click Import official taxi file, query the raw file or managed table, list snapshots and run the time travel experiment. The sample NYC file is downloaded from the official NYC TLC CDN, not bundled. A local copy at `workspaces/nyc-taxi/data/raw/yellow_tripdata_2024-01.parquet` also works. The downloader checks Parquet magic bytes and prints SHA-256; it does not authenticate content against a pinned checksum. The raw table view is set at startup or on import.

In another terminal while the server is running:

```sh
pnpm run cli status
pnpm run cli import
pnpm run cli query "SELECT count(*) FROM lake.main.trips"
pnpm run cli snapshots
pnpm run cli demo
```

The HTTP preview returns at most 500 rows (not a total query resource cap). The CLI calls the same HTTP service, not a second database writer. Use `pnpm start path/to/workspace` for a different workspace; for offline test/benchmark use the same path via `ODS_WORKSPACE` or the benchmark argument. A native DuckDB catalog has a single owning process; do not launch integration/NYC tests or another server against the live catalog. No authentication, sandbox, cancellation, or untrusted SQL support. Local trusted use only. No CORS; loopback-only host/origin guards are defense in depth, not isolation.

## Benchmark (server stopped)

```sh
pnpm run bench
```

It uses the actual downloaded NYC file; CSV is generated from its four required columns, not synthetic rows. Benchmark sets four threads and 1 GB engine memory limit, compares direct CSV/Parquet scans and a DuckLake materialization with identical aggregates, validates exact decimal aggregation and row results before timing, rotates order and collects warm runs, median/p95, source SHA-256, engine version, hardware metadata and materialization time. The original Parquet has additional columns; physical storage size is not directly comparable to the projected CSV. The test does not simulate object store/network or cold-cache, and is not a distributed Spark comparison. RSS is a point-in-time process measure, not peak memory. Run repeats independently, change `ODS_THREADS` and `ODS_REPS` if desired. `benchmark-results.json` is generated locally.

## Workspace state

- `workspace.json`: human/Agent-readable source definition, versioned in Git if desired.
- `data/raw/`: original source; never modified by import.
- `metadata.ducklake`: native DuckDB-backed transaction metadata owned by DuckLake.
- `data/lake/`: managed Parquet data and delete files; never manually modify.
- `queries/`: user SQL assets; examples in `examples/queries.sql`.
- `tmp/`: execution spill directory.

Absolute managed storage path is recorded at attach. Moving a workspace requires documented DuckLake relocation/override and verification; copying the directory alone is not guaranteed portable. Use a fresh catalog for a moved teaching workspace or follow official migration guidance. `import` is idempotent for this fixed one-file example: does not replace an existing trips table or sync changed sources. Incremental ingestion and unified logical Catalog belong to lesson 2.

## Status in this repository (verified 2026-12-03)

Unlike the original delivery, this copy has been fully executed on Windows 11 (Node v24, pnpm 11.22, DuckDB Neo 2.0.1-r.1):

- `pnpm test`: 6 passed, 0 failed.
- `pnpm run test:integration`: passed (real DuckLake transaction round-trip).
- `pnpm run test:nyc`: passed — raw Parquet vs `lake.main.trips` equivalence verified on 2,964,624 rows.
- Server + CLI smoke test: status / import / query / snapshots / demo all verified.
- `pnpm run bench`: passed end-to-end (consistency-checked before timing). Median on this machine (Windows 11, DuckDB 2.0.1, threads=4): aggregate CSV 117.2 ms / Parquet 21.0 ms / **DuckLake 15.1 ms**; selective CSV 177.6 ms / Parquet 33.4 ms / **DuckLake 16.3 ms**. This run also caught and fixed a real bug: the CSV read declared `PULocationID` as `BIGINT` while Parquet stores `INT32`, and the node driver returns the two as different JSON types, so the consistency assertion failed until the column was declared `INTEGER`.

`docs/verification.md` is kept unchanged as the original author's environment record.

## Validation status at delivery

Dependency-free unit tests and TypeScript syntax can be checked in the authoring environment. npm DNS and NYC download DNS were unavailable, and no DuckDB or DuckLake binary was installed; native integration tests, web startup, data download, NYC queries and performance measurements were not executed here. See `docs/verification.md` for observed output. Run the full commands on a connected machine and report any errors; there are no fabricated performance numbers.

## Source references

- Databricks architecture: https://docs.databricks.com/aws/en/getting-started/high-level-architecture/
- Lakehouse: https://docs.databricks.com/aws/en/lakehouse/
- DuckDB Neo: https://duckdb.org/docs/stable/clients/node_neo/overview
- DuckLake attach: https://ducklake.select/docs/stable/duckdb/usage/connecting
- DuckLake snapshots: https://ducklake.select/docs/stable/duckdb/usage/snapshots
- DuckLake time travel: https://ducklake.select/docs/stable/duckdb/usage/time_travel
- NYC data: https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page

License selection is proposed Apache-2.0; confirm before public release. No third-party code or data bundled.
