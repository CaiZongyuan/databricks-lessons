# Open Data Studio v0.2 — Unified Catalog & Data Ingestion
Incremental extension of the v0.1 lesson project. Node 22.16+, npm, DuckDB Neo + DuckLake extension, Hono. Trusted single-user localhost only. The package pins the v0.1 native DuckDB dependency, whose installation must be confirmed in the target environment. No lockfile was generated in the offline authoring environment. See `docs/verification.md` before relying on the database features.

## Run

```bash
npm install
npm run cli -- init
npm run cli -- fetch-months 2024-01
npm run cli -- fetch-zones
npm start
```

In a second terminal:

```bash
npm run cli -- sources
npm run cli -- sync nyc-yellow
npm run cli -- sync nyc-zones
npm run cli -- catalog
npm run cli -- checkpoint
npm run cli -- asset lake.bronze.yellow_trips
npm run cli -- fetch-months 2024-02 2024-03
npm run cli -- sync nyc-yellow
npm run cli -- sync nyc-yellow
npm run cli -- query "SELECT _ods_file_key, count(*) FROM lake.bronze.yellow_trips GROUP BY 1 ORDER BY 1"
```

Open http://127.0.0.1:4310. The Web Studio supports catalog, source registry, sync, checkpoint, preview, SQL, and old time travel/demo actions. Use default workspace `workspaces/nyc-taxi`; for custom workspace pass `npm start -- PATH` and set `ODS_WORKSPACE` to the same path for fetch commands and tests. `ODS_URL` overrides CLI service base. Existing v0.1 manifest and DuckLake are reused; `lake.main.trips` remains a separate legacy table, never copied into the new Bronze table. Re-ingest original January file to populate the new tracked table. Back up the old workspace while stopped before migration.

Official data: https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page. The CLI downloads only known TLC paths to a temp file, checks Parquet magic/nonempty CSV and publishes via hard link without overwriting. Use a filesystem supporting hard links, or manually download official files into data/raw using atomic rename. A manually supplied file is not independently authenticated; the ledger's origin is the expected official URL, not proof of remote origin. Do not modify published files in place. Corrected files fail explicitly and require a reviewed migration/new source generation (not implemented). Raw filenames are the logical file IDs; the source registry only supports yellow monthly Parquet and the zone CSV. Reference data updates also fail closed. Raw records are not cleaned or deduplicated across distinct non-identical files. Source descriptions/owner/enabled are editable in `sources.json`; source identities/targets and format are code-defined.

## Design

- `connectors.ts`: Source definitions, registry, local file discovery, staging, SHA-256, official download.
- `catalog.ts`: Resource types, schema fingerprint, simple privilege evaluator, file decision.
- `ingestion.ts`: Derived catalog, schema introspection, external file preview, source summary, sync and committed ledger. `lake.ts` owns a single serialized DB connection.
- `lake.ods_system.ingested_files`: committed source/key/hash, bytes, rows, schema, expected origin URL, loaded time. Data insert and ledger insert use one DuckLake transaction. Reports in `runs/` are informational, not the checkpoint. A batch may partially succeed file-by-file. Failed sync exits nonzero in CLI. A failed COMMIT/uncertain connection requires restart and ledger inspection; do not blindly clear state. Staging directories after hard crashes can be removed only when the service is stopped.
- Strict inferred schema comparison (order-independent); drift, changed content, same content under another key, missing required columns fail. No automatic reconciliation, CDC, cursor connector or full resync yet. CSV fields are strings, use explicit casts. `_ods_*` columns identify source and file content.
- Catalog reflects live DuckLake tables and discovered raw files. `lake.external.*` is a *logical external file asset*, not a registered physical external SQL table; preview reads directly. `lake.raw.files` is a logical directory/volume. Function/model are types for later, not executable resources. Source `owner` is descriptive. Policy example requires namespace grants + object privilege, not UC compatibility or security enforcement. Any trusted SQL can read accessible files; no credentials, roles, multi-tenant security, row masks or network service exposure. Catalog does not prevent direct mutations by other trusted clients. Never modify the ledger/data outside the owning API.

## Tests and benchmark

```bash
npm test                    # pure Node unit tests, no installed packages required
# stop web service first
npm run test:integration    # actual DuckLake, tiny explicit synthetic test fixtures only
npm run test:nyc            # real files, requires Jan-Mar and zones downloads
npm run bench:ingest        # fresh temporary workspaces; 3 rounds by default
npm run bench               # v0.1 format comparison, preserved
```

`benchmark-ingestion-results.json` contains per-run times, per-file results, median/p95, hashes, hardware and versions. Timing includes staging and full hash of every discovered file, even on replay, so no-op does not mean O(new bytes). No cold cache claim, no measured results included. Real NYC test checks per-file row counts and aggregated totals vs raw files. Tiny fixtures are solely for transaction/rollback correctness, not the demo or benchmark. See `examples/queries.sql`.

## API additions
GET `/api/catalog`, `/api/sources`, `/api/checkpoint`, `/api/asset?name=...`, `/api/policy-demo`; POST `/api/sync` with `{ "sourceId": "nyc-yellow" }`. Source sync can report failed files with HTTP 200 to show partial progress. Check `failed` and ledger. All old v0.1 API routes remain; old import/history use legacy table. `GET /api/asset` returns up to 20 rows. No authentication; bind 127.0.0.1 only.

## Upstream reading
- Unity Catalog objects: https://docs.databricks.com/aws/en/data-governance/unity-catalog/securable-objects
- UC OSS service: https://github.com/unitycatalog/unitycatalog/blob/main/server/src/main/java/io/unitycatalog/server/service/TableService.java
- Lakekeeper: https://github.com/lakekeeper/lakekeeper/blob/main/docs/docs/developer-guide.md
- Mirage: https://github.com/strukto-ai/mirage
- dlt: https://github.com/dlt-hub/dlt/blob/devel/dlt/extract/incremental/transform.py
- ingestr: https://github.com/bruin-data/ingestr/blob/main/main.go
- OpenDAL: https://github.com/apache/opendal/tree/main/core
- DuckLake transactions: https://www.ducklake.select/docs/stable/duckdb/advanced_features/transactions

This is a teaching prototype, not Databricks API compatibility or a production governance service.
