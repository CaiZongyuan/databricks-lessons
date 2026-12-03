<div align="center">

# 🚕 Databricks Lessons

**用开源工具在本地重造 Databricks——一课一个 Notebook，贯穿真实 NYC 出租车数据。**

[![Python](https://img.shields.io/badge/Python-3.13%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/DuckDB-2.x-FFF100?logo=duckdb&logoColor=black)](https://duckdb.org/)
[![DuckLake](https://img.shields.io/badge/Format-DuckLake-F5A623)](https://ducklake.select/)
[![Built with Jupyter](https://img.shields.io/badge/Made%20with-Jupyter-F37626?logo=jupyter&logoColor=white)](https://jupyter.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[English](README.md) | **简体中文**

</div>

---

## ✨ 这个仓库是什么？

[Databricks](https://www.databricks.com/) 是目前最主流的 Lakehouse 平台，但它的核心思想——列式存储、表格式、ACID 快照、数据目录、流水线、语义层、Agent 工具链——都可以**用开源工具在本地重实现**，一台笔记本就够，零云成本。

这个仓库就是我这段学习旅程的记录：

- 🎯 **一课一个可运行的 Notebook。** 先学习 Databricks 某项能力的设计原理，再用开源替代方案在本地把同样的能力做出来。
- 🚕 **一套数据贯穿全程**——纽约 TLC 官方公开的 [出租车行程数据](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)（黄车 2024-01，约 296 万条行程），每课都在同一份真实数据上展开。
- 🦆 **本地技术栈**：[DuckDB](https://duckdb.org/)（计算）· [Parquet](https://parquet.apache.org/)（存储）· [DuckLake](https://ducklake.select/)（表格式），后续课程会逐步扩展。

## 📖 学习记录

| 日期 | 课程 | 状态 | 笔记 |
| --- | --- | --- | --- |
| 2026-12-03 | 01 · Lakehouse 基础架构 | ✅ 完成 | [`notebook/lesson1.ipynb`](notebook/lesson1.ipynb) · [ODS v0.1](src/ods/) · [基准测试](benchmark-results.json) · [学习笔记](docs/lesson-01.md) |
| 2026-12-03 | 02 · 统一数据目录与数据接入 | ✅ 完成 | [ODS v0.2](ods/) · [学习笔记](docs/lesson-02.md) |
| — | 03 · 数据工程与流水线 | 🔜 计划中 | — |
| — | 04 · 数据分析与交互式工作台 | 🔜 计划中 | — |
| — | 05 · 机器学习与多模态 AI | 🔜 计划中 | — |
| — | 06 · Agent 原生数据与 AI 平台 | 🔜 计划中 | — |

### 📘 第一课：Lakehouse 基础架构（2026-12-03 完成）

Notebook：[`notebook/lesson1.ipynb`](notebook/lesson1.ipynb) —— 从原始 Parquet 文件到带版本管理的数据湖，完整走一遍：

| 步骤 | 学到了什么 | 实测结果 |
| --- | --- | --- |
| **数据准备** | TLC 按月发布 Parquet 文件；下载单元格带缓存和"已存在即跳过"，保证可重复执行 | `yellow_tripdata_2024-01.parquet`，约 50 MB |
| **直查文件** | `read_parquet()` 把文件当表查——不导入、不建表，直接 SQL | 直接对文件统计出 2,964,624 条行程 |
| **聚合分析** | 按上客地点统计行程数与平均金额 | 132 号区域（JFK 机场）：145,240 次，均价 `$76.58` |
| **Parquet 内幕** | 行组切分、逐列编码、ZSTD 压缩、min/max 统计信息 | 3 个行组 × 约 105 万行，共 19 列 |
| **执行计划** | `EXPLAIN ANALYZE` 展示投影裁剪与谓词下推 | `trip_distance > 5` 只读了 **11.1 MB**（文件约 50 MB） |
| **DuckLake** | 元数据目录 + Parquet 数据文件；每次写入生成快照 | `ATTACH` 本地湖，`CREATE TABLE ... AS SELECT` 建表 |
| **时间旅行** | `AT (VERSION => ...)` 查询任意历史快照 | 同一张表，旧版本 `amount = 10`，当前版本 `25` |
| **事务** | 完整 ACID：`BEGIN` → `UPDATE` → `ROLLBACK` 数据复原 | 改成 `999` 后回滚，数据原样 |
| **Schema 演进** | `ALTER TABLE ... ADD COLUMN` 不影响历史 | 新增 `status VARCHAR` 列，快照完好 |

除了 Notebook，第一课还交付了 **[Open Data Studio v0.1](src/ods/)**——从零实现的本地 Lakehouse 工作空间（课程 TypeScript 版的 Python 移植，已发布 [GitHub Release](https://github.com/CaiZongyuan/databricks-lessons/releases/tag/v0.1)）：

- 🧩 **引擎适配层**（`src/ods/engine.py`）——DuckDB + DuckLake 的全部细节隔离在一个类里；
- 🔌 **统一服务接口**（`src/ods/service.py`、`src/ods/api.py`）——CLI、HTTP API（`/api/status·import·query·snapshots·history·demo`）与未来的 MCP/Agent 工具共用同一服务层，带只读 SQL 防护；
- ✅ **23 项测试**对照课程的 10 项正确性验收清单——包括课程环境没跑成的四项（持久化、时间旅行、回滚、导入一致性），本机全部实测通过；
- 📊 **基准测试**（`ods bench`）：真实数据上的 CSV vs Parquet vs DuckLake 对比，先验证一致性再计时——选择性过滤 **DuckLake 18.5 ms、裸 Parquet 36.9 ms、CSV 267.6 ms**；完整报告见 [`docs/lesson-01.md`](docs/lesson-01.md) 与 [`benchmark-results.json`](benchmark-results.json)。

## 🗺️ 课程路线图

每节课都是"一个 Databricks 能力 ↔ 一组开源实现"的对照：

| # | 课程 | Databricks 概念 | 本地开源实现 |
| --- | --- | --- | --- |
| 01 | Lakehouse 基础 | 数仓 → 数据湖 → Lakehouse、Spark/Photon、Delta Lake、时间旅行 | DuckDB · Parquet · DuckLake |
| 02 | 目录与接入 | Unity Catalog、Lakeflow Connect、CDC、Auto Loader | 轻量目录注册 · 连接器 · 增量同步 |
| 03 | 数据工程 | Medallion 架构、Lakeflow 流水线、增量计算、Expectations | SQL 资产 + 流水线执行器 · dbt/SQLMesh 思想 · Dagster 式资产 · 血缘与数据质量 |
| 04 | 交互式分析 | SQL Warehouse、Metric Views、AI/BI 仪表盘、Notebook | 语义层 · Marimo · Mosaic · Perspective · Vega-Lite |
| 05 | 机器学习与多模态 AI | MLflow、Feature Store、Model Serving、Mosaic AI | 本地实验存储 · 最小特征引擎 · HTTP 推理服务 · Daft · Lance · CLIP |
| 06 | Agent 原生平台 | Genie、Agent Bricks、MCP 与 Skills、Agent 评估 | MCP Server · 计划驱动执行 · 沙箱与审批 · 确定性验证器 |

> 💡 长期想法（借鉴我所学的这套课程）：这些课程最终会累积成一个增量演进的本地平台——**一个面向 Agent 和人类共同使用的、本地优先的开放数据与 AI 工作环境**。Databricks 提供平台蓝图，DuckDB 这类工具让它小到能装进笔记本。

## 📂 仓库结构

```
databricks-lessons/
├── notebook/
│   └── lesson1.ipynb        # 第一课 · Lakehouse 基础架构（中文注释）
├── ods/                     # ⭐ Open Data Studio v0.2 —— 课程原版 TypeScript 工程（pnpm 管理）
│   ├── src/                 #   lake / catalog（资源模型）/ connectors（SDK+注册表）/ ingestion（事务化账本）
│   ├── tests/               #   unit 12 · integration · NYC 三个月真实增量
│   ├── web/index.html       #   本地工作台 UI
│   ├── scripts/             #   benchmark（三源对比）· benchmark-ingestion（增量收益）
│   └── AGENTS.md            #   给 Coding Agent 的操作守则
├── src/ods/                 # ODS v0.1 的 Python 移植（第一课交付）
│   ├── engine.py            #   DuckDB + DuckLake 引擎适配层
│   ├── service.py           #   统一应用服务（只读防护、串行队列）
│   ├── api.py               #   FastAPI HTTP 接口
│   ├── cli.py               #   `uv run ods ...`
│   └── bench.py             #   CSV / Parquet / DuckLake 基准测试
├── tests/                   # Python 正确性测试（课程验收清单，pytest）
├── docs/lesson-01.md        # 第一课学习笔记（中文）
├── benchmark-results.json   # 真实基准测试结果
├── .data/                   # 数据集与本地湖文件（已 gitignore，运行时自动创建）
└── pyproject.toml           # uv 管理的 Python 项目（duckdb、fastapi 等）
```

后续课程增加时的规划：

```
├── notebook/
│   ├── lesson2.ipynb ... lesson6.ipynb
├── docs/
│   └── lesson-02.md ... lesson-06.md
└── ods/                     # 随课程演进：v0.2 目录与接入 → … → v1.0 Agent 原生平台
```

## 🚀 快速开始

需要 [Python 3.13+](https://www.python.org/) 和 [uv](https://docs.astral.sh/uv/)。

```bash
git clone https://github.com/CaiZongyuan/databricks-lessons.git
cd databricks-lessons
uv sync
```

然后用 VS Code 或 Jupyter 打开 `notebook/lesson1.ipynb`，选择 `databricks-lessons` 内核运行。

也可以全程用命令行 / HTTP API：

```bash
uv run ods init                                     # 初始化工作空间（幂等）
uv run ods download                                 # 下载数据集（约 50 MB）
uv run ods import                                   # 导入 DuckLake
uv run ods query "SELECT COUNT(*) FROM lake.main.trips"
uv run ods serve                                    # HTTP API（127.0.0.1:4310）
uv run pytest                                       # 正确性测试
uv run ods bench                                    # CSV / Parquet / DuckLake 基准测试
```

- 第一个单元格会**自动下载**数据集（约 50 MB）到 `.data/`，已存在则自动跳过。
- 部分网络无法直连 TLC 的 CDN：可配置代理，或从[官方数据页](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)手动下载后放入 `.data/`。
- 完整跑完整个 Notebook 在普通笔记本上大约一分钟。

### 🏢 Open Data Studio v0.2（TypeScript · pnpm）

`ods/` 是课程第二课的交付物（在 v0.1 上增量开发；Apache-2.0；为 pnpm 做了适配：锁定 `@duckdb/node-api@2.0.1-r.1` + 添加 `packageManager` 字段并提交 lockfile）。需要 Node ≥ 22.16 和 [pnpm](https://pnpm.io/)：

```bash
cd ods
pnpm install
pnpm test                      # 12 项单元测试：目录模型 · Connector SDK · 接入账本 · v0.1 协议
pnpm start                     # 工作台 + API：http://127.0.0.1:4310
```

另开一个终端（服务需在运行；注意 pnpm 传参不需要 `--`）：

```bash
pnpm run cli init                          # 工作空间在 ods/workspaces/nyc-taxi
pnpm run cli fetch-months 2024-02 2024-03  # 下载更多月份（nyc-yellow 源）
pnpm run cli fetch-zones                   # 出租车区域对照表（CSV，保留字符串）

pnpm run cli sync nyc-yellow               # 事务化接入 -> lake.bronze.yellow_trips
pnpm run cli sync nyc-yellow               # 重复执行：全部 skipped（账本幂等）
pnpm run cli catalog                       # 源注册表 + 资产清单（5 类资产、三层命名空间）
pnpm run cli checkpoint                    # 接入账本（逐文件 sha256/行数/时间）
pnpm run cli policy-demo                   # 教学用权限评估（USE_CATALOG→USE_SCHEMA→SELECT）
pnpm run cli query "SELECT _ods_file_key, count(*) FROM lake.bronze.yellow_trips GROUP BY 1"
```

其它验证：`pnpm run test:integration`（接入回滚、重启恢复、schema 冲突）· `pnpm run test:nyc`（v0.1 文件/湖一致性 + 三个月真实增量计数与聚合等价，已实测 9,554,778 行）· `pnpm run bench:ingest`（首载 vs 增量 vs replay）——跑之前先停服务。

> DuckLake 目录是单所有者进程：跑测试或 benchmark 前先停掉 server。SQL 防护只是交互层保护；权限评估器仅用于教学、不在执行路径上强制。仅限本地可信环境使用。

## 📚 参考资料

- [Databricks Lakehouse 文档](https://docs.databricks.com/aws/en/lakehouse/) · [平台架构](https://docs.databricks.com/aws/en/getting-started/high-level-architecture/) · [Free Edition](https://www.databricks.com/learn/free-edition)
- [DuckLake 文档](https://ducklake.select/docs) —— 快照、时间旅行、事务
- [DuckDB 文档](https://duckdb.org/docs/) —— `read_parquet`、`parquet_metadata`、`EXPLAIN ANALYZE`
- [NYC TLC 行程数据](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)

## 📄 许可证

[MIT](LICENSE) —— 学习笔记，取走对你有用的部分即可。
