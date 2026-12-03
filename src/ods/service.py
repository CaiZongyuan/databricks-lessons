"""统一应用服务层：CLI / HTTP API / 未来的 MCP Server、Agent Tools 都调用这一层。

这是课程材料强调的第二个架构原则：
"后续 Web UI、CLI、MCP Server 和 Agent Tools 都应该使用统一的应用服务接口。"

查询防护说明：这里的只读校验属于【交互层防护】，用于防止课堂演示中的误操作，
不构成安全隔离。v0.1 只适用于本地可信用户，不应直接暴露到公网。
"""

from __future__ import annotations

import re
import threading

import duckdb

from .engine import DuckLakeEngine, _relation_to_json
from .workspace import Workspace, init_workspace


class ServiceError(RuntimeError):
    """应用服务层错误（输入不合法、前置条件不满足等）。"""


# ---------------------------------------------------------------------------
# 只读 SQL 校验
# ---------------------------------------------------------------------------
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT = re.compile(r"--[^\n]*")

# 允许的语句开头：SELECT / WITH（CTE）
_READ_ONLY_START = re.compile(r"^(select|with)\b", re.I)

# 即使写在 CTE 里，这些写操作关键字也不允许出现
_FORBIDDEN_KEYWORDS = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|copy|pragma|call|"
    r"vacuum|analyze|set|reset|export|checkpoint)\b",
    re.I,
)


def validate_readonly_sql(sql: str) -> str:
    """校验并规范化一条只读 SQL，返回去掉尾分号后的干净语句。"""
    if not sql or not sql.strip():
        raise ServiceError("SQL 不能为空")

    cleaned = _BLOCK_COMMENT.sub(" ", sql)
    cleaned = _LINE_COMMENT.sub(" ", cleaned).strip()
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()

    if ";" in cleaned:
        raise ServiceError("不允许多条语句（检测到多余的 ';'）")
    if not _READ_ONLY_START.match(cleaned):
        raise ServiceError("只允许 SELECT 查询（以 SELECT 或 WITH 开头）")
    if _FORBIDDEN_KEYWORDS.search(cleaned):
        raise ServiceError("只读查询中包含被禁止的写操作关键字")

    return cleaned


# ---------------------------------------------------------------------------
# 应用服务
# ---------------------------------------------------------------------------
class OdsService:
    """ODS v0.1 的全部业务能力，与传输层（HTTP/CLI）无关。"""

    def __init__(self, ws: Workspace, preview_limit: int = 20) -> None:
        self._ws = ws
        self._preview_limit = preview_limit
        # Serial Queue：所有操作串行化，失败任务不影响后续任务。
        # 用 RLock 是因为部分方法会在持锁状态下再次获取同一把锁。
        self._lock = threading.RLock()
        self._engine: DuckLakeEngine | None = None

    # -- 生命周期 ----------------------------------------------------------
    @property
    def engine(self) -> DuckLakeEngine:
        with self._lock:
            if self._engine is None:
                self._engine = DuckLakeEngine(self._ws)
            return self._engine

    def close(self) -> None:
        with self._lock:
            if self._engine is not None:
                self._engine.close()
                self._engine = None

    def __enter__(self) -> "OdsService":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- 业务操作 ----------------------------------------------------------
    def init(self) -> dict:
        return init_workspace(self._ws)

    def status(self) -> dict:
        with self._lock:
            config = self._ws.load_config()
            tables = self.engine.list_tables()
            return {
                "workspace": str(self._ws.root),
                "version": config.get("version"),
                "lake_metadata": str(self._ws.lake_metadata_path),
                "lake_files": str(self._ws.lake_files_dir),
                "tables": [
                    {"name": f"lake.main.{t}", "rows": self.engine.count(f"lake.main.{t}")}
                    for t in tables
                ],
                "raw_data_ready": self._ws.raw_data_file.exists(),
            }

    def import_trips(self, source=None) -> dict:
        with self._lock:
            return self.engine.import_trips(source=source)

    def query(self, sql: str, limit: int | None = 200) -> dict:
        cleaned = validate_readonly_sql(sql)
        with self._lock:
            final_sql = cleaned
            if limit is not None:
                # 查询预览：外层包一层 LIMIT，正确构造而不是字符串拼接用户输入
                final_sql = f"SELECT * FROM ({cleaned}) LIMIT {int(limit)}"
            try:
                rel = self.engine.execute(final_sql)
            except duckdb.Error as e:
                # 引擎错误统一转成 ServiceError，失败任务不会污染连接状态
                raise ServiceError(f"SQL 执行失败：{e}") from e
            return _relation_to_json(rel)

    def snapshots(self) -> list[dict]:
        with self._lock:
            return self.engine.snapshots()

    def history(self, snapshot_id: int, table: str = "lake.main.trips",
                limit: int | None = None) -> dict:
        with self._lock:
            tables = {f"lake.main.{t}" for t in self.engine.list_tables()}
            if table not in tables:
                raise ServiceError(f"湖中还没有 {table} 表，请先执行导入（ods import）")
            return self.engine.preview_table_at(
                snapshot_id, table=table,
                limit=limit if limit is not None else self._preview_limit,
            )

    def demo(self) -> dict:
        with self._lock:
            return self.engine.run_demo()
