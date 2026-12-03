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

### 正确性测试：10 项验收逐项拆解

> 顺序很重要：**先正确性，后性能**。一个会丢数据、会指错版本的系统，跑分再快也毫无意义。
> 课程把 10 项验收列成清单，就是把"我觉得没问题"变成"每一项都能被机器验证"。

| # | 测试项 | 测什么 | 为什么重要（不测会怎样） | 我们的测试 |
| --- | --- | --- | --- | --- |
| 1 | Workspace 初始化 | 重复执行 `init` 不覆盖已有配置 | manifest 记录数据源等元信息，若被覆盖，工作空间的"身份"就被静默改写 | `test_workspace_init_is_idempotent`：连跑两次，断言配置字节级不变 |
| 2 | SQL 字符串转义 | `'it''s'` 这类含引号/特殊字符的字面量原样往返 | 转义错了轻则查询报错，重则注入；这是 SQL 拼接的第一课 | `test_sql_special_characters`：含 `"` `☕` 的字面量往返一致 |
| 3 | SQL 查询限制 | 拒绝写操作、多语句（`SELECT 1; DROP TABLE t`）、空输入 | 把"只读"变成机器约束；同时认清边界——这是交互层防护，不是安全沙箱 | `test_query_rejects_invalid_sql`：6 种非法输入全部抛错 |
| 4 | 查询预览限制 | 外层 `LIMIT` 正确构造，`truncated` 标记准确 | 300 万行结果直接推给浏览器会打爆前端。细节：TS 版取 `LIMIT n+1` 来判断"还有更多" | `test_query_preview_limit`：50 行表 `limit=5` 只回 5 行 |
| 5 | Snapshot ID 精度 | u64 快照 ID 在 JSON 序列化往返后保持精确 | JS 的 Number 只有 53 位安全整数，2^53 以上**静默丢失**——时间旅行会指错版本，最阴险的 bug。TS 端 `snapshotId()` 甚至会拒绝超出 i64 的串 | `test_snapshot_ids_keep_integer_precision`：JSON 往返后仍精确相等 |
| 6 | Serial Queue | 队列中第一个任务抛错，后续任务照常执行 | Web 服务天然并发，DuckDB 连接不支持无保护并发；若锁释放写在 catch 外，一次失败就卡死整个服务 | `test_failed_task_does_not_break_following_tasks`：先制造失败，再验证后续查询返回 42 |
| 7 | DuckLake 持久化 | 进程退出后，新引擎实例重新 ATTACH 同一元数据文件，数据仍在 | 内存库不留数据，DuckLake 的承诺是"元数据文件 + 数据文件"持久化 | `test_ducklake_persistence_across_engines`：两个独立引擎实例交接数据 |
| 8 | Time Travel | 更新后按建表快照 ID 查询，值仍是更新前的（10 → 25） | 湖格式版本管理的核心承诺。坑：快照 0 是"初始空状态"，必须用 `current_snapshot()` 拿到的 ID | `test_time_travel_returns_historical_row` |
| 9 | 事务回滚 | `BEGIN → UPDATE → ROLLBACK` 后读到旧值（25 而不是 999） | 回滚的价值就是"未提交的数据绝对不可见" | `test_rollback_does_not_publish` |
| 10 | NYC 导入一致性 | 原始 Parquet 与湖表的行数、`SUM(total_amount)`（DECIMAL 精确到分）完全一致 | 导入是一切后续分析的地基，导入错了后面全错 | `test_nyc_import_consistency`：296 万行逐项对账 |

双实现对照：Python 版（`tests/`，pytest）覆盖全部 10 项 + HTTP API 层 4 项 + bench 流程 1 项，合计 23 passed；TS 原版（`ods/tests/unit.test.ts`）覆盖第 1–6 项，正好 6/6。跑法：

```bash
uv run pytest          # Python：23 passed
cd ods && pnpm test    # TS：6 passed
```

## 四、Benchmark：CSV vs Parquet vs DuckLake 详解

### 为什么这么设计：五条原则

1. **控制变量**：三种数据访问方式跑在同一个 DuckDB 引擎上（`threads=4`，`memory_limit=1GB`）。我们要比较的是"存储格式"，不是"数据库"——引擎一换，数字就失去可比性。
2. **一致性先行**：任何计时之前，三个源对同一 SQL 的结果必须 **deep-equal**（行多重集一致、金额 DECIMAL 精确到分）。不一致直接终止——给一个算错的结果计时毫无意义。这条原则还真能抓 bug，见下文真实案例。
3. **预热 + 轮换**：先空跑几轮消除首次 IO/解析噪声；然后**交替轮换**三源的执行顺序，消除"排在后面恰好占了缓存便宜"的顺序偏差。
4. **统计口径**：报 **median**（抗离群点）和 **p95**（看尾部延迟），不看平均数；每一轮计时都顺手断言结果一致，防止"跑快了但算错了"。
5. **可追溯**：记录源文件 SHA-256、DuckDB 版本、CPU/内存/平台、线程与内存配置——换台机器数字不同是正常的，关键是能说清"当时是什么环境"。

### 一次 bench 内部发生什么（时序）

```
1. 校验原始 Parquet 存在（否则提示先 ods download）
2. 从真实文件生成四列 CSV 投影（tpep_pickup_datetime, PULocationID,
   total_amount, trip_distance）—— 不是合成数据！
3. CTAS 把 Parquet 物化进临时 DuckLake（同时计时导入耗时）
4. 三源分别跑 Workload A/B → deep-equal 一致性校验（不计入成绩）
5. 预热 W 轮 + 交替计时 R 轮（每轮都重新校验结果）
6. 计算 median / p95 / min / max，记录导入耗时与三类文件大小
7. 写 benchmark-results.json（SHA-256、版本、硬件、配置）
```

### Workload A / B 各自回答什么问题

- **A · 全量聚合**（`GROUP BY PULocationID`）：考验"读得快不快"——纯扫描 + 聚合吞吐。
- **B · 选择性过滤**（单日 + `trip_distance > 5`）：考验"读得聪明不聪明"——谓词下推和统计信息能跳过多少数据。

### 实操

**前置条件：停掉所有服务**（`pnpm start` / `uv run ods serve`）——DuckLake 元数据是单所有者文件，锁冲突会直接报错。

```bash
# Python 版：结果写项目根 benchmark-results.json
uv run ods bench                       # 默认 8 轮计时 + 2 轮预热
ODS_REPS=3 uv run ods bench            # 快速冒烟

# TS 版：结果写 ods/benchmark-results.json（已 gitignore）
cd ods && pnpm run bench
ODS_THREADS=8 ODS_REPS=9 pnpm run bench
```

### 实测数字（2026-12-03，Windows 11，DuckDB 2.0.1，296 万行）

Python 版：

| Workload | CSV | Parquet | DuckLake |
| --- | ---: | ---: | ---: |
| A · 全量聚合（median） | 235.5 ms | 37.1 ms | **32.2 ms** |
| B · 选择性过滤（median） | 267.6 ms | 36.9 ms | **18.5 ms** |
| B · P95 | 347.6 ms | 39.2 ms | **21.7 ms** |

TS 版（同一台机器，另一套驱动）：

| Workload | CSV | Parquet | DuckLake |
| --- | ---: | ---: | ---: |
| A · 全量聚合（median） | 117.2 ms | 21.0 ms | **15.1 ms** |
| B · 选择性过滤（median） | 177.6 ms | 33.4 ms | **16.3 ms** |

⚠️ 两套实现的**绝对值不可横向硬比**（语言驱动不同、CSV 细节不同、机器状态不同），要看的是**相对关系**——两套独立实现得出了同样的排序：DuckLake ≤ Parquet ≪ CSV，且 Workload B 上 DuckLake 优势最大。

### 结果解读

1. **CSV 比列式格式慢 5~10 倍**：文本解析代价高，且无法做投影裁剪与统计过滤。
2. **Workload A 上 DuckLake 与 Parquet 差距小，Workload B 上差距拉大到一倍**：过滤条件越 selective，DuckLake 元数据（min/max 统计、文件组织）能跳过的数据越多——"湖的价值随查询选择性放大"。
3. **DuckLake 有导入开销**（CTAS 0.85 s、快照管理），换来事务、时间旅行与更聪明的文件筛选。单文件直读 Parquet 永远是"最低开销"基线。
4. 文件大小：Parquet 47.6 MB；CSV 四列投影 96.4 MB；DuckLake 数据文件 115.8 MB——湖的价值在管理与版本，**不在单文件压缩率**。

### 真实案例：一致性校验抓到的 bug

TS 原版脚本把 CSV 投影的 `PULocationID` 声明成 `BIGINT`，而 Parquet 里它是 `INT32`。DuckDB 的 node 驱动返回 JSON 时，BIGINT 变字符串 `'1'`、INT32 是数字 `1`——**数值相等但类型不同**，deep-equal 直接失败，计时根本没开始。修复：CSV 列声明改 `INTEGER`。

这个案例的两层价值：① 课程作者当年因环境无网从未跑过这个脚本，bug 沉睡到我们第一次真实运行才暴露——**"待实测"不等于"没问题"**；② 一致性校验连"值对但类型不对"都能抓住，如果跳过校验直接计时，得到的是一份看似漂亮但建立在错误对比上的报告。

### 常见误读与边界

1. 预热缓存条件 ≠ 冷启动（生产首次查询会更慢）；
2. 单机 ≠ Spark 分布式（没有 shuffle 与网络开销，数字不可外推）；
3. CSV 是四列投影，96 MB vs 48 MB 的体积**不可直接比较**（列数不同）；
4. benchmark 是本机相对比较，不是"DuckLake 比 X 快 N 倍"的普适结论。

### 复现清单

```bash
# 0) 停掉所有服务          1) 确认 .data/yellow_tripdata_2024-01.parquet 在位
uv run ods bench           # 或 cd ods && pnpm run bench
# 3) 打开 benchmark-results.json 对照：consistency 三项必须全 true
# 4) 调参重跑：ODS_REPS / ODS_THREADS（TS）或 --runs/--warmup（Python）
# 5) 换一台机器跑，对比 environment 字段
```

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
- **BIGINT ≠ INT32**：DuckDB node 驱动对 BIGINT 返回字符串、对 INT32 返回数字。同一列在 CSV 投影里声明成 BIGINT、在 Parquet 里是 INT32，值相同但 JSON 类型不同，deep-equal 直接失败——benchmark 一致性校验就是这样抓到课程原版脚本的 bug 的（详见第四节）。
