"""引擎适配层（Engine Adapter）：把 DuckDB + DuckLake 的所有细节隔离在这里。

课程材料强调的架构选择：
- 主应用与计算引擎同进程运行，但引擎职责必须通过 Adapter 隔离；
- 未来若要替换 / 并存其他计算引擎，只需新增 Adapter，不必重写整个 Workspace。

注意：所有公开方法内部通过一把互斥锁串行化（Serial Queue），
保证一个线程的失败不会影响后续任务的执行。
"""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

import duckdb

from .workspace import Workspace


class EngineError(RuntimeError):
    """引擎层错误。"""


class DuckLakeEngine:
    """封装一个 DuckDB 内存连接，并挂载工作空间的本地 DuckLake。"""

    def __init__(self, ws: Workspace, threads: int = 4, memory_limit: str = "1GB") -> None:
        self._ws = ws
        self._lock = threading.Lock()
        ws.ensure_dirs()

        # 不传路径 = 纯内存数据库；元数据持久化全部交给 DuckLake
        self._con = duckdb.connect()
        self._con.execute(f"SET threads = {int(threads)}")
        self._con.execute(f"SET memory_limit = '{memory_limit}'")

        # ducklake 扩展首次使用需要联网下载，之后本地缓存、可离线
        self._con.execute("INSTALL ducklake")
        self._con.execute("LOAD ducklake")

        # 元数据文件与数据文件统一放 .data/lake/（与 lesson1.ipynb 一致）。
        # 使用绝对路径，避免 DuckLake 相对路径解析受工作目录影响。
        meta = ws.lake_metadata_path.resolve().as_posix()
        files = ws.lake_files_dir.resolve().as_posix() + "/"
        self._con.execute(
            f"ATTACH IF NOT EXISTS 'ducklake:{meta}' AS lake (DATA_PATH '{files}')"
        )

    # ------------------------------------------------------------------
    # 基础能力
    # ------------------------------------------------------------------
    def execute(self, sql: str):
        """串行化执行任意 SQL，返回 duckdb 关系对象（仅限内部与测试使用）。"""
        with self._lock:
            return self._con.sql(sql)

    def close(self) -> None:
        with self._lock:
            self._con.close()

    # ------------------------------------------------------------------
    # 表管理
    # ------------------------------------------------------------------
    def list_tables(self) -> list[str]:
        rel = self.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_catalog = 'lake' AND table_schema = 'main' "
            "ORDER BY table_name"
        )
        return [row[0] for row in rel.fetchall()]

    def import_trips(self, source: Path | None = None) -> dict:
        """把原始 NYC Parquet 数据登记为湖表 lake.main.trips（CTAS）。"""
        src = (source or self._ws.raw_data_file).resolve()
        if not src.exists():
            raise EngineError(
                f"找不到原始数据文件：{src}\n"
                "请先执行 `ods download`（或 lesson1.ipynb 的下载单元格）。"
            )
        started = datetime.now()
        self.execute(
            f"CREATE OR REPLACE TABLE lake.main.trips AS "
            f"SELECT * FROM read_parquet('{src.as_posix()}')"
        )
        elapsed = (datetime.now() - started).total_seconds()
        count = self.execute("SELECT COUNT(*) FROM lake.main.trips").fetchall()[0][0]
        return {"table": "lake.main.trips", "rows": int(count),
                "source": str(src), "import_seconds": round(elapsed, 3)}

    def count(self, table: str) -> int:
        rel = self.execute(f"SELECT COUNT(*) FROM {table}")
        return int(rel.fetchall()[0][0])

    # ------------------------------------------------------------------
    # 快照与时间旅行
    # ------------------------------------------------------------------
    def snapshots(self) -> list[dict]:
        """列出所有快照。snapshot_id 是 u64 大整数，必须保留 int 精度。"""
        rel = self.execute(
            "SELECT snapshot_id, snapshot_time, schema_version "
            "FROM lake.snapshots() ORDER BY snapshot_id DESC"
        )
        return [
            {
                "snapshot_id": int(row[0]),  # 保持 Python int，禁止转 float
                "snapshot_time": row[1].isoformat() if row[1] is not None else None,
                "schema_version": int(row[2]),
            }
            for row in rel.fetchall()
        ]

    def current_snapshot_id(self) -> int:
        rel = self.execute("SELECT id FROM lake.current_snapshot()")
        rows = rel.fetchall()
        if not rows:
            raise EngineError("湖中还没有任何快照（先建表或导入数据）")
        return int(rows[0][0])

    def preview_table_at(self, snapshot_id: int, table: str = "lake.main.trips",
                         limit: int = 20) -> dict:
        """时间旅行：预览指定快照版本的表内容。"""
        snapshot_id = int(snapshot_id)  # 拒绝 float/str 偷偷溜进来
        rel = self.execute(
            f"SELECT * FROM {table} AT (VERSION => {snapshot_id}) LIMIT {int(limit)}"
        )
        return _relation_to_json(rel)

    # ------------------------------------------------------------------
    # 事务演示（更新 / 历史查询 / 回滚）
    # ------------------------------------------------------------------
    def run_demo(self, table: str = "lake.main.lesson1_demo") -> dict:
        """完整演示：建表 → 更新 → 对比历史版本 → 事务回滚。"""
        with self._lock:
            self._con.execute(f"DROP TABLE IF EXISTS {table}")
            self._con.execute(
                f"CREATE TABLE {table} AS SELECT 1 AS id, 10 AS amount"
            )
            create_version = self._con.execute(
                "SELECT id FROM lake.current_snapshot()"
            ).fetchone()[0]

            self._con.execute(f"UPDATE {table} SET amount = 25 WHERE id = 1")
            at_old = self._con.sql(
                f"SELECT * FROM {table} AT (VERSION => {int(create_version)})"
            ).fetchall()
            at_now = self._con.sql(f"SELECT * FROM {table}").fetchall()

            self._con.execute("BEGIN TRANSACTION")
            self._con.execute(f"UPDATE {table} SET amount = 999")
            self._con.execute("ROLLBACK")
            after_rollback = self._con.sql(f"SELECT * FROM {table}").fetchall()

        return {
            "table": table,
            "create_snapshot_id": int(create_version),
            "row_at_create_snapshot": [list(r) for r in at_old],
            "row_after_update": [list(r) for r in at_now],
            "row_after_rollback": [list(r) for r in after_rollback],
        }


def _relation_to_json(rel) -> dict:
    """把 duckdb 关系对象转成可 JSON 化的结构（int 精度、时间戳 iso 格式）。"""
    columns = list(rel.columns)
    rows = []
    for row in rel.fetchall():
        rows.append([
            v.isoformat() if isinstance(v, datetime) else v for v in row
        ])
    return {"columns": columns, "rows": rows, "row_count": len(rows)}
