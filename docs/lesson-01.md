# 第一课学习笔记：Lakehouse 与平台基础架构

> 完成日期：2026-12-03 · 配套代码：[`notebook/lesson1.ipynb`](../notebook/lesson1.ipynb) + [`src/ods/`](../src/ods/)

## 交付物清单

| 交付物 | 位置 | 状态 |
| --- | --- | --- |
| 本地验证 Notebook（DuckDB / Parquet / DuckLake） | `notebook/lesson1.ipynb` | ✅ 全部单元格实测通过 |
| Open Data Studio v0.1（Python 版） | `src/ods/` | ✅ CLI / HTTP API / 快照 / 时间旅行 |
| 正确性测试（对照课程 10 项验收标准） | `tests/` | ✅ 23 passed |
| 三源基准测试（CSV / Parquet / DuckLake） | `ods bench` → `benchmark-results.json` | ✅ 真实数据实测 |
| 课程知识总结与自测 | 本文档 | ✅ |

## 一、本课知识体系

| 层 | 技术 | 职责 |
| --- | --- | --- |
| 平台 | Databricks | 统一数据、计算、治理与 AI |
| 计算 | Spark / DuckDB | 数据计算引擎（DuckDB：嵌入式、多线程、向量化） |
| 表格式 | Delta / Iceberg / DuckLake | 事务、表结构、版本与快照 |
| 内存格式 | Apache Arrow | 内存中的列式表示与交换（不是必须经过的存储层） |
| 文件格式 | Apache Parquet | 持久化列式文件（行组 + 逐列编码压缩 + 统计信息） |
| 存储 | Local FS / S3 | 底层数据文件存储 |

核心结论：

1. **已经有 Parquet，为什么还要 DuckLake？** 文件只是字节，DuckLake 在其上提供可靠的表、事务与快照语义（元数据 + 数据文件分离）。
2. **列式存储的收益**：投影裁剪（只读需要的列）+ 谓词下推（扫描层过滤）。实测 `trip_distance > 5` 的查询只读了 11.1 MB（文件约 50 MB）。
3. **计算存储分离**是逻辑解耦，与是否微服务/Kubernetes 部署无关。
4. **不允许直接修改 DuckLake 管理的 Parquet 文件**——会破坏元数据、快照与实际文件的一致性。

## 二、Databricks 实操（待补做）

课程 Part 6 需要真实的 Databricks 环境，注册 [Free Edition](https://www.databricks.com/learn/free-edition) 后按以下步骤补做，并与本地结果对照：

1. New → Add or upload data → 上传 `yellow_tripdata_2024-01.parquet` → 建表 `nyc_taxi`
2. `SELECT COUNT(*) FROM nyc_taxi` —— 应得到 **2,964,624**（与本地一致）
3. `DESCRIBE TABLE / DESCRIBE DETAIL / DESCRIBE HISTORY nyc_taxi` —— 观察数据文件数量、存储位置、表格式与操作历史
4. 建 `lesson1_demo` 表（Delta），验证 Delta Lake 的 Time Travel 与回滚，对照本地 DuckLake 的行为

## 三、Open Data Studio v0.1

按课程架构用 Python 实现（课程原版为 TypeScript/Hono，本仓库技术栈为 Python）：

```
CLI（uv run ods）  ─┐
HTTP API（FastAPI）─┤──► OdsService 统一应用服务 ──► DuckLakeEngine 引擎适配层 ──► DuckDB + DuckLake
未来 MCP / Agent  ──┘         （只读校验、串行队列）      （引擎细节全部隔离）
```

- **统一服务接口**：所有入口共用 `OdsService`，未来 Web UI / MCP Server / Agent Tools 不直连 DuckDB。
- **引擎适配层**：主应用与计算引擎同进程，但引擎职责通过 Adapter 隔离，便于将来替换引擎。
- **API**：`GET /api/status` · `POST /api/import` · `POST /api/query` · `GET /api/snapshots` · `GET /api/history/{id}` · `POST /api/demo`
- **查询防护**：只允许单条 `SELECT/WITH` 语句，拒绝写关键字与多语句。这是**交互层防护**，不是安全隔离，不能暴露公网。

常用命令：

```bash
uv run ods init        # 初始化工作空间（幂等）
uv run ods download    # 下载数据集（已存在则跳过）
uv run ods import      # 导入 NYC 数据为湖表
uv run ods query "SELECT COUNT(*) FROM lake.main.trips"
uv run ods snapshots   # 查看快照
uv run ods demo        # 更新 / 历史 / 回滚演示
uv run ods serve       # 启动 HTTP API（127.0.0.1:4310）
uv run ods bench       # 三源基准测试
uv run pytest          # 正确性测试
```

### 测试结果（2026-12-03 实测）

| 测试项 | 验收标准 | 结果 |
| --- | --- | --- |
| Workspace 初始化 | 重复执行不覆盖配置 | ✅ |
| SQL 字符串转义 | 正确处理特殊字符 | ✅ |
| SQL 查询限制 | 拒绝非法输入及多语句 | ✅ |
| 查询预览限制 | 正确构造 LIMIT | ✅ |
| Snapshot ID | 保留大整数精度 | ✅ |
| Serial Queue | 失败任务不影响后续任务 | ✅ |
| DuckLake 持久化 | 重启后数据一致 | ✅（课程环境"待实测"项，本机已实测） |
| Time Travel | 正确查询历史记录 | ✅（同上） |
| 事务回滚 | 不发布回滚的数据 | ✅（同上） |
| NYC 数据导入 | 原始数据与 Lakehouse 结果一致 | ✅ 2,964,624 行（同上） |

另有 HTTP API 层测试 4 项、Benchmark 流程测试 1 项（合成小数据），合计 **23 passed**。

## 四、Benchmark：CSV vs Parquet vs DuckLake

方法（课程 Part 9 设计）：同一份 2024-01 数据，计算引擎固定 DuckDB（threads=4，memory_limit=1GB），先验证三个数据源聚合结果**完全一致**再计时；预热 2 轮 + 交替计时 8 轮，取 Median / P95。

### 实测结果（Windows 11，20 逻辑核，DuckDB 2.0.1）

导入/生成：DuckLake CTAS 导入 **0.853 s**，CSV 四列投影生成 **0.487 s**

| Workload | CSV | Parquet | DuckLake |
| --- | ---: | ---: | ---: |
| A · 全量聚合（median） | 235.5 ms | 37.1 ms | **32.2 ms** |
| B · 选择性过滤（median） | 267.6 ms | 36.9 ms | **18.5 ms** |
| B · P95 | 347.6 ms | 39.2 ms | **21.7 ms** |

文件大小：Parquet 47.6 MB；CSV 四列投影 96.4 MB（同数据更占空间）；DuckLake 数据文件 115.8 MB（未压缩列存 + 元数据，导入快照 0.85 s）。

### 解读（不预设结论，以数据为准）

1. **CSV 比列式格式慢约 6~7 倍**：文本解析代价高，且无法做投影裁剪与统计过滤。
2. **Workload B 中 DuckLake 比直接读 Parquet 快约一倍**（36.9 → 18.5 ms）：DuckLake 的元数据（min/max 统计、文件组织）让过滤下推更有效——这正是"用元数据换性能"的思路，也是 Databricks 表格式管理的价值所在。
3. **DuckLake 引入了元数据开销**（导入 0.85 s、快照管理），换来的是事务、时间旅行与更聪明的文件筛选。单文件直读 Parquet 仍然是"最低开销"基线。
4. 边界：单机、预热缓存、固定单月数据；CSV 为四列投影，文件大小不可与完整 Parquet 直接比较。

后续性能路线（课程规划）：全年多文件 → 多年数据内存溢写 → 并发队列 → 本地 vs S3 → DuckDB vs Spark。

## 五、自测答案

1. 已经有 Parquet，为什么还需要 DuckLake？——**为了提供可靠的表、事务与快照语义**
2. Arrow 和 Parquet 最核心的区别？——**Arrow 用于内存表示，Parquet 用于持久化存储**
3. DuckDB 为什么适合作为轻量 Lakehouse 的默认引擎？——**嵌入式、多线程、向量化，降低部署成本**
4. 计算存储分离是否必须使用微服务？——**不需要，逻辑解耦和物理部署是两个问题**
5. 为什么不允许直接修改 DuckLake 管理的 Parquet 文件？——**会破坏元数据、快照及实际文件的一致性**

## 六、踩坑记录

- **DuckLake 快照从 0 开始**：快照 0 是湖的"初始空状态"，建表产生快照 1。`AT (VERSION => 0)` 查不到任何表，时间旅行要用建表时的快照 ID（`lake.current_snapshot()` 返回的那个）。
- **DuckLake 相对路径**：`DATA_PATH` 的解析与工作目录有关，且元数据文件要求父目录已存在。ODS 里显式解析为绝对路径再拼 `ATTACH` 语句。
- **DuckDB 2.x API 变化**：`Relation` 不再支持 `fetchone()`（结果不驻留，避免重复执行），改用 `fetchall()`；`con.execute().fetchone()`（连接级 API）仍可用。
- **并发占用**：DuckLake 元数据是单文件 DuckDB 库，`ods serve` 与 `ods bench` 不能同时跑（会报"文件被占用"）。
