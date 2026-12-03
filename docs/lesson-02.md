# 第二课学习笔记：统一数据目录与数据接入

> 完成日期：2026-12-03 · 配套代码：[`ods/`](../ods/)（Open Data Studio **v0.2**，TypeScript + pnpm）
> 在 v0.1 基础上增量开发，v0.1 的 API 与 `lake.main.trips` 全部保留。

## 交付物清单

| 交付物 | 位置 | 状态 |
| --- | --- | --- |
| ODS v0.2：Catalog 资源模型 / Connector SDK / 事务化接入账本 | `ods/src/{catalog,connectors,ingestion}.ts` | ✅ |
| 正确性测试（unit 12 + integration 2 + NYC 2） | `ods/tests/` | ✅ 16/16 全部通过 |
| 真实三个月 NYC 数据增量导入（2024-01/02/03 + zones） | `pnpm run cli sync` | ✅ 9,554,778 行 |
| 接入基准（首载 / 增量 / replay） | `pnpm run bench:ingest` | ✅ |
| 课程知识总结与踩坑 | 本文档 | ✅ |

## 一、概念 → 本地实现映射

课程 Part 1–5 讲的概念，在 v0.2 里各有一个可运行对应物：

| 课程概念（Databricks 语境） | 本地对应（ODS v0.2） | 代码位置 |
| --- | --- | --- |
| Unity Catalog 三层命名空间 `catalog.schema.object` | 资产名强制三段式（`lake.bronze.yellow_trips`），解析失败即报错 | `catalog.ts` |
| Managed / External Table / Volume / Function / Model | 五类 `AssetKind`，Catalog 里同时列出湖表、原始文件（external）与逻辑 volume | `catalog.ts` |
| Privileges（USE_CATALOG → USE_SCHEMA → SELECT） | 教学用权限评估器：逐层检查授权链，owner 直通；**仅教学演示，不在 SQL 路径上强制执行** | `catalog.ts evaluateAccess` |
| Lakeflow Connect / 源注册表 | `sources.json` + 默认源（nyc-yellow→Bronze、nyc-zones→reference），`discover/stage` 两段式 Connector 接口 | `connectors.ts` |
| 事务性接入账本 + Checkpoint | `lake.ods_system.ingested_files` 表：数据与账本**同一事务**提交，即"数据即快照的 checkpoint" | `ingestion.ts` |
| Auto Loader 的"文件身份识别" | `decideFile(key, sha256, prior)` 四态决策：`load / skip / conflict / duplicate-content` | `catalog.ts` |
| Schema Evolution 防护 | `assertSourceSchema` + 规范化 schema 指纹；与前次指纹不符 → **拒绝提交**（schema drift 阻断） | `catalog.ts` |

三种 Metadata（课程 1.3）的落位：**业务元数据**（sources.json 的描述/负责人）、**技术元数据**（information_schema + DESCRIBE 派生的列清单）、**存储元数据**（DuckLake 自己的快照/文件账本）——v0.2 的 catalog() 把三者合成一份资产视图。

## 二、一次 sync 内部发生什么（时序）

```
discover   枚举 data/raw/ 中符合源命名规则的文件（按文件名排序，保证确定性）
   ↓
stage      原子暂存：私有目录拷贝 → 校验 Parquet 魔数 → 计算 SHA-256
           （发布方用原子 rename 发布、不原地改文件；暂存副本保证"哈希的字节=引擎读的字节"）
   ↓
recheck    在持有进程内重查账本（防并发窗口），decideFile 决策：
           load(新文件) / skip(同 key 同哈希) / conflict(同 key 异哈希→人工对账)
           / duplicate-content(异 key 同内容)
   ↓
validate   DESCRIBE 断言必需列存在 + schema 指纹与前次提交比对（drift → 拒绝）
   ↓
事务       BEGIN → CREATE TABLE IF NOT EXISTS (LIMIT 0) → INSERT BY NAME 数据
           → INSERT 账本 → COMMIT          ← 数据与账本原子提交
   ↓
失败路径   任意一步抛错 → ROLLBACK → 文件级 failed 结果（不影响其余文件）
           若 COMMIT 本身不确定 → 报"事务状态不确定，重启服务并对账"（诚实失败）
   ↓
收尾       清理暂存目录；运行报告原子写入 runs/<runId>.json（账本才是权威）
```

两个值得品味的测试（课程材料没细讲，代码里才有）：

- **注入失败**（`failAfterInsert`）：INSERT 成功后、账本写入前抛错——验证 ROLLBACK 后数据与账本都不留残影（`ingestion.test.ts`）。这正是"数据 + 账本必须同事务"的原因。
- **原子发布**：`stage()` 拒绝符号链接、要求普通文件——防止发布方"先发布后改内容"绕过哈希。

## 三、与 Unity Catalog OSS / Lakekeeper 的对照

| 维度 | Unity Catalog OSS | Lakekeeper | ODS v0.2 |
| --- | --- | --- | --- |
| 定位 | 数据 + AI 资产统一目录 | 开放 Lakehouse 的 Iceberg REST 目录 | 教学用最小资源模型 |
| 接口 | REST（Table/Volume/Function/Model） | Iceberg Catalog REST + 凭证服务 | 进程内函数 + HTTP API |
| 凭证 | 转发短期凭证 | Credential Vending（给客户端发限时定位凭证） | 无（本地可信单用户） |
| 权限 | 完整继承模型 | Rancher 风格外部授权 | 教学评估器（无继承） |

学习要点（课程 Part 3）：**Catalog 的本质是"API 后面的一致性 + 治理"**，不是文件浏览器；Credential Vending 解决的是"客户端不该拿到长期密钥"的问题。

## 四、实测记录（2026-12-03，真实数据）

- 数据：2024-01（2,964,624 行）+ 02（3,007,526）+ 03（3,582,628）+ zones CSV，全部真实下载（SHA-256 记录于账本）
- `sync nyc-yellow` 首次：discovered=3, loaded=3；**再次 sync：skipped=3**（账本幂等）
- 增量聚合等价：`lake.bronze.yellow_trips` 按 `_ods_file_key` 分组计数 = 逐文件直读计数；三文件 UNION ALL 聚合 = Bronze 聚合
- `sync nyc-zones`：CSV 以 `read_csv_auto(all_varchar=true)` 装载（reference 语义：字段保留字符串）
- policy-demo：analyst 有 SELECT（USE_CATALOG + USE_SCHEMA + SELECT 齐备）；MODIFY 被拒，缺失项 `MODIFY ON lake.bronze.yellow_trips`
- 测试：unit 12 / integration 2 / nyc 2，**16/16 通过**（含注入失败回滚、schema conflict、重启恢复）
- `pnpm run bench:ingest`（median）：initial 783 ms / incremental 865 ms / **replay 214 ms**——账本 skip 的收益 ≈ 3.7×

## 五、踩坑记录

- **pnpm 传参不带 `--`**：`pnpm run cli -- import` 会把 `--` 原样传给脚本导致"未知命令"。npm 的习惯在 pnpm 下要改。
- **CDN 有两个域名**：`d37ci6vzuychsu.cloudfront.net`（本机直连失败）与 `d37ci6vzurychx.cloudfront.net`（课程代码所用，本机可用）。第一课 Notebook 里用的是前者——跨课程保持数据源配置一致时要留意。
- **Windows 句柄延迟释放**：杀掉 node 进程后立刻删其工作目录可能报"Device or resource busy"；稍等或逐个子目录删除即可。服务进程必须先于测试/基准停止。
- **`_ods_` 是保留前缀**：账本溯源列（`_ods_source_id/_ods_file_key/_ods_sha256`）在 `canonicalSchema` 里被保护，源数据若含同名列会被拒绝——避免接入系统与业务字段冲突。
- **`INSERT BY NAME`**：按列名插入而不是按位置——上游列顺序变化不会错位，配合 schema 指纹共同防御结构漂移。

## 六、知识自检

1. Catalog 和文件浏览器的区别？——Catalog 维护**资产身份 + 授权 + 生命周期**，文件浏览器只列路径。
2. 为什么数据与账本要同一个事务？——否则崩溃后会出现"数据有了但账本不知道"（重复导入）或"账本有了但数据没有"（幻影文件）。
3. checkpoint 为什么比 connector 重要？——connector 决定"能不能拉"，checkpoint 决定"该不该拉"；丢 checkpoint 的代价是全量重放或数据重复。
4. 同名不同内容的文件为什么是 conflict 而不是覆盖？——已有下游消费旧版本时，静默覆盖等于悄悄篡改历史，必须人工对账。
5. schema drift 为什么默认阻断？——Bronze 是原始事实层，结构变化属于事件而非日常，应显式迁移而不是悄悄吞下。
