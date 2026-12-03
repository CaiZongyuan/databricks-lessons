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
| 2026-12-03 | 01 · Lakehouse Foundations | ✅ Done | [`notebook/lesson1.ipynb`](notebook/lesson1.ipynb) |
| — | 02 · Catalog & Ingestion | 🔜 Planned | — |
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
├── .data/                   # datasets & local lake files (gitignored, auto-created)
│   ├── yellow_tripdata_2024-01.parquet
│   └── lake/                # DuckLake metadata + data files (created at runtime)
├── pyproject.toml           # uv-managed Python project (duckdb, pyarrow)
└── README.md
```

Planned as lessons grow:

```
├── notebook/
│   ├── lesson2.ipynb ... lesson6.ipynb
├── docs/                    # per-lesson reading notes
└── src/ods/                 # Open Data Studio — incremental platform built across lessons
```

## 🚀 Quickstart

Requires [Python 3.13+](https://www.python.org/) and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/CaiZongyuan/databricks-lessons.git
cd databricks-lessons
uv sync
```

Then open `notebook/lesson1.ipynb` in VS Code or Jupyter and pick the `databricks-lessons` kernel.

- The first cell **auto-downloads** the dataset (~50 MB) into `.data/` and skips it on later runs.
- Some networks can't reach the TLC CDN directly — configure a proxy or download the file manually from the [official data page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) into `.data/`.
- Running the notebook end-to-end takes roughly a minute on a laptop.

## 📚 References

- [Databricks Lakehouse docs](https://docs.databricks.com/aws/en/lakehouse/) · [Architecture](https://docs.databricks.com/aws/en/getting-started/high-level-architecture/) · [Free Edition](https://www.databricks.com/learn/free-edition)
- [DuckLake documentation](https://ducklake.select/docs) — snapshots, time travel, transactions
- [DuckDB documentation](https://duckdb.org/docs/) — `read_parquet`, `parquet_metadata`, `EXPLAIN ANALYZE`
- [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)

## 📄 License

[MIT](LICENSE) — learning notes, take whatever helps.
