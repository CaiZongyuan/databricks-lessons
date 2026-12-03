"""Open Data Studio (ODS) —— 课程配套的本地 Lakehouse 工作空间。

第一课交付的 v0.1 核心：
- engine.DuckLakeEngine   引擎适配层：隔离 DuckDB + DuckLake 的所有细节
- service.OdsService      统一应用服务：状态 / 导入 / 查询 / 快照 / 历史 / 演示
- api.create_app          HTTP API（FastAPI）：CLI / Web / Agent 共用同一服务接口
- cli.main                命令行入口（uv run ods ...）
- bench.run_benchmark     CSV vs Parquet vs DuckLake 三源基准测试
"""

__version__ = "0.1.0"
