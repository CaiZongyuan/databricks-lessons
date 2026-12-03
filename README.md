<div align="center">

# 🚕 Databricks Lessons

**Learning Databricks by rebuilding it with open-source tools — one lesson, one notebook, real NYC Taxi data.**

[![Python](https://img.shields.io/badge/Python-3.13%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/DuckDB-2.x-FFF100?logo=duckdb&logoColor=black)](https://duckdb.org/)
[![DuckLake](https://img.shields.io/badge/Format-DuckLake-F5A623)](https://ducklake.select/)
[![Built with Jupyter](https://img.shields.io/badge/Made%20with-Jupyter-F37626?logo=jupyter&logoColor=white)](https://jupyter.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**English** | [简体中文](README.zh-CN.md)

</div>

---

## ✨ What is this?

[Databricks](https://www.databricks.com/) is the leading lakehouse platform — but most of its ideas (columnar storage, table formats, ACID snapshots, catalogs, pipelines, semantic layers, agent tooling) can be **understood by rebuilding them locally with open-source tools**, on a laptop, with zero cloud cost.

This repo is my personal learning log for that journey:

- 🎯 **One lesson = one runnable notebook.** Study how Databricks designs a capability, then reproduce the same capability locally with open-source alternatives.
- 🚕 **One dataset all the way through** — the official [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) (Yellow Taxi, 2024-01, ~2.96 M trips), so every lesson builds on the same real data.
- 🦆 **The local stack**: [DuckDB](https://duckdb.org/) (compute) · [Parquet](https://parquet.apache.org/) (storage) · [DuckLake](https://ducklake.select/) (table format) — and more to come in later lessons.

## 📖 Learning log

| Date | Lesson | Status | Notes |
| --- | --- | --- | --- |
| 2026-12-03 | 01 · Lakehouse Foundations | ✅ Done | [`notebook/lesson1.ipynb`](notebook/lesson1.ipynb) · [ODS v0.1](src/ods/) · [benchmarks](benchmark-results.json) · [notes](docs/lesson-01.md) |
| 2026-12-03 | 02 · Catalog & Ingestion | ✅ Done | [ODS v0.2](ods/) · [notes](docs/lesson-02.md) |
| — | 03 · Data Engineering & Pipelines | 🔜 Planned | — |
| — | 04 · Interactive Analytics | 🔜 Planned | — |
| — | 05 · Machine Learning & Multimodal AI | 🔜 Planned | — |
| — | 06 · Agent-native Data & AI Platform | 🔜 Planned | — |

### 📘 Lesson 01 — Lakehouse Foundations (completed 2026-12-03)

Notebook: [`notebook/lesson1.ipynb`](notebook/lesson1.ipynb) — from raw Parquet files to a versioned lake, step by step:

| Step | What I learned | Verified result |
| --- | --- | --- |
| **Data prep** | NYC TLC publishes monthly Parquet files on CloudFront; caching + skip-if-exists keeps the notebook re-runnable | `yellow_tripdata_2024-01.parquet`, ~50 MB |
| **Query files directly** | `read_parquet()` treats files as tables — no import, no DDL, just SQL | 2,964,624 trips counted straight from the file |
| **Aggregation** | Top pickup locations by trip count & average fare | Zone `132` (JFK Airport): 145,240 trips, avg `$76.58` |
| **Parquet internals** | Row groups, per-column encodings & ZSTD compression, min/max stats | 3 row groups × ~1.05 M rows, 19 columns |
| **Query execution** | `EXPLAIN ANALYZE` shows projection pruning & predicate pushdown | Only **11.1 MB read** (vs ~50 MB file) for `trip_distance > 5` |
| **DuckLake** | Metadata catalog + Parquet data files; every write creates a snapshot | `ATTACH` local lake, `CREATE TABLE ... AS SELECT` |
| **Time travel** | `AT (VERSION => ...)` queries any historical snapshot | Same table returned `amount = 10` (old) and `25` (new) |
| **Transactions** | Full ACID: `BEGIN` → `UPDATE` → `ROLLBACK` restores data | Update to `999` fully rolled back |
| **Schema evolution** | `ALTER TABLE ... ADD COLUMN` without breaking history | `status VARCHAR` added, snapshots unaffected |

Beyond the notebook, Lesson 1 also ships **[Open Data Studio v0.1](src/ods/)** — a local lakehouse workspace rebuilt from scratch (Python port of the course's TypeScript version), packaged as a [GitHub release](https://github.com/CaiZongyuan/databricks-lessons/releases/tag/v0.1):

- 🧩 **Engine adapter** (`src/ods/engine.py`) — all DuckDB + DuckLake details isolated behind one class;
- 🔌 **Unified service API** (`src/ods/service.py`, `src/ods/api.py`) — CLI, HTTP API (`/api/status·import·query·snapshots·history·demo`) and future MCP/Agent tools share one service layer, with read-only SQL guarding;
- ✅ **23 tests** mirror the course's 10-item correctness checklist — including the four items the course environment couldn't run (persistence, time travel, rollback, import consistency), all verified here;
- 📊 **Benchmark** (`ods bench`): CSV vs Parquet vs DuckLake on the real data, consistency-checked before timing — selective filtering runs **18.5 ms on DuckLake vs 36.9 ms raw Parquet vs 267.6 ms CSV**; full report in [`docs/lesson-01.md`](docs/lesson-01.md) and [`benchmark-results.json`](benchmark-results.json).

## 🗺️ The roadmap

Each lesson pairs a Databricks capability with the open-source pieces used to rebuild it locally:

| # | Lesson | Databricks concepts | Local open-source approach |
| --- | --- | --- | --- |
| 01 | Lakehouse Foundations | Warehouse → Lake → Lakehouse, Spark/Photon, Delta Lake, time travel | DuckDB · Parquet · DuckLake |
| 02 | Catalog & Ingestion | Unity Catalog, Lakeflow Connect, CDC, Auto Loader | Lightweight catalog registry · connectors · incremental sync |
| 03 | Data Engineering | Medallion architecture, Lakeflow pipelines, IVM, expectations | SQL assets + pipeline runner · dbt/SQLMesh ideas · Dagster-style assets · lineage & data quality |
| 04 | Interactive Analytics | SQL Warehouse, Metric Views, AI/BI Dashboards, Notebooks | Semantic layer · Marimo · Mosaic · Perspective · Vega-Lite |
| 05 | ML & Multimodal AI | MLflow, Feature Store, Model Serving, Mosaic AI | Local experiment store · minimal feature engine · HTTP serving · Daft · Lance · CLIP |
| 06 | Agent-native Platform | Genie, Agent Bricks, MCP & Skills, Agent evaluation | MCP server · plan-driven execution · sandbox & approvals · deterministic verifiers |

> 💡 The long-term idea (borrowed from the course I'm following): these lessons grow into an incremental local platform — **an agent-and-human-friendly, local-first, open data & AI workbench**. Databricks provides the blueprint; DuckDB-style tools make it pocket-sized.

## 📂 Repository layout

```
databricks-lessons/
├── notebook/
│   └── lesson1.ipynb        # Lesson 01 · Lakehouse foundations (Chinese annotated)
├── ods/                     # ⭐ Open Data Studio v0.2 — course's TypeScript original (pnpm)
│   ├── src/                 #   lake / catalog (resource model) / connectors (SDK+registry) / ingestion (transactional ledger)
│   ├── tests/               #   unit 12 · integration · NYC incremental (3 real months)
│   ├── web/index.html       #   local workbench UI
│   ├── scripts/             #   benchmark (CSV/Parquet/DuckLake) · benchmark-ingestion (incremental benefit)
│   └── AGENTS.md            #   operating rules for coding agents
├── src/ods/                 # Python port of ODS v0.1 (Lesson 01 deliverable)
│   ├── engine.py            #   DuckDB + DuckLake engine adapter
│   ├── service.py           #   unified application service (read-only guard, serial queue)
│   ├── api.py               #   FastAPI HTTP interface
│   ├── cli.py               #   `uv run ods ...`
│   └── bench.py             #   CSV / Parquet / DuckLake benchmark
├── tests/                   # Python correctness tests (course checklist, pytest)
├── docs/lesson-01.md        # lesson 01 study notes (Chinese)
├── benchmark-results.json   # real benchmark output
├── .data/                   # datasets & local lake files (gitignored, auto-created)
└── pyproject.toml           # uv-managed Python project (duckdb, fastapi, ...)
```

Planned as lessons grow:

```
├── notebook/
│   ├── lesson2.ipynb ... lesson6.ipynb
├── docs/
│   └── lesson-02.md ... lesson-06.md
└── ods/                     # grows each lesson: v0.2 catalog/ingestion → ... → v1.0 agent-native
```

## 🚀 Quickstart

Requires [Python 3.13+](https://www.python.org/) and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/CaiZongyuan/databricks-lessons.git
cd databricks-lessons
uv sync
```

Then open `notebook/lesson1.ipynb` in VS Code or Jupyter and pick the `databricks-lessons` kernel.

Or drive everything from the CLI / HTTP API:

```bash
uv run ods init                                     # init workspace (idempotent)
uv run ods download                                 # fetch dataset (~50 MB)
uv run ods import                                   # load into DuckLake
uv run ods query "SELECT COUNT(*) FROM lake.main.trips"
uv run ods serve                                    # HTTP API on 127.0.0.1:4310
uv run pytest                                       # correctness tests
uv run ods bench                                    # CSV / Parquet / DuckLake benchmark
```

- The first cell **auto-downloads** the dataset (~50 MB) into `.data/` and skips it on later runs.
- Some networks can't reach the TLC CDN directly — configure a proxy or download the file manually from the [official data page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) into `.data/`.
- Running the notebook end-to-end takes roughly a minute on a laptop.

### 🏢 Open Data Studio v0.2（TypeScript · pnpm）

`ods/` is the course's Lesson-2 delivery on top of v0.1 (Apache-2.0; adapted for pnpm: pinned `@duckdb/node-api@2.0.1-r.1` + `packageManager` + committed lockfile). Requires Node ≥ 22.16 and [pnpm](https://pnpm.io/):

```bash
cd ods
pnpm install
pnpm test                      # 12 unit tests: catalog model · connector SDK · ingestion ledger · v0.1 protocol
pnpm start                     # workbench + API on http://127.0.0.1:4310
```

In another terminal (server must be running; note pnpm needs no `--` before args):

```bash
pnpm run cli init                          # workspace at ods/workspaces/nyc-taxi
pnpm run cli fetch-months 2024-02 2024-03  # download more months (nyc-yellow source)
pnpm run cli fetch-zones                   # taxi zone lookup (CSV, kept as strings)

pnpm run cli sync nyc-yellow               # transactional ingest -> lake.bronze.yellow_trips
pnpm run cli sync nyc-yellow               # re-run: all files skipped (ledger idempotence)
pnpm run cli catalog                       # source registry + assets (5 kinds, 3-level namespace)
pnpm run cli checkpoint                    # ingestion ledger (per-file sha256/rows/loadedAt)
pnpm run cli policy-demo                   # educational privilege evaluator (USE_CATALOG→USE_SCHEMA→SELECT)
pnpm run cli query "SELECT _ods_file_key, count(*) FROM lake.bronze.yellow_trips GROUP BY 1"
```

Other checks: `pnpm run test:integration` (ingestion rollback, restart, schema conflict) · `pnpm run test:nyc` (v0.1 raw-vs-lake equivalence + 3-month incremental counts & aggregate equivalence, verified 9,554,778 rows) · `pnpm run bench:ingest` (initial vs incremental vs replay) — all with the server stopped.

> The DuckLake catalog is single-owner: stop the server before tests or benchmarks. The ingestion SQL guard is interaction-level protection, not a security boundary; the privilege evaluator is educational and not enforced. Local trusted use only.

## 📚 References

- [Databricks Lakehouse docs](https://docs.databricks.com/aws/en/lakehouse/) · [Architecture](https://docs.databricks.com/aws/en/getting-started/high-level-architecture/) · [Free Edition](https://www.databricks.com/learn/free-edition)
- [DuckLake documentation](https://ducklake.select/docs) — snapshots, time travel, transactions
- [DuckDB documentation](https://duckdb.org/docs/) — `read_parquet`, `parquet_metadata`, `EXPLAIN ANALYZE`
- [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)

## 📄 License

[MIT](LICENSE) — learning notes, take whatever helps.
