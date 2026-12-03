"""正确性测试：对应课程材料 Part 9.1 的验收清单。

材料中标记为"待实测"的四项（DuckLake 持久化 / Time Travel / 事务回滚 /
NYC 数据导入一致性）在本仓库中全部真实执行并验证。
"""

from __future__ import annotations

import json

import duckdb
import pytest

from ods.engine import DuckLakeEngine
from ods.service import OdsService, ServiceError, validate_readonly_sql
from ods.workspace import Workspace, download_raw_data, init_workspace


# ---------------------------------------------------------------------------
# 1. Workspace 初始化：重复执行不覆盖配置
# ---------------------------------------------------------------------------
def test_workspace_init_is_idempotent(tmp_workspace: Workspace) -> None:
    first = init_workspace(tmp_workspace)
    created_at = first["config"]["created_at"]

    second = init_workspace(tmp_workspace)  # 再次初始化
    assert second["status"] == "exists"
    assert second["config"]["created_at"] == created_at  # 未被覆盖


# ---------------------------------------------------------------------------
# 2. SQL 字符串转义：正确处理特殊字符
# ---------------------------------------------------------------------------
def test_sql_special_characters(service: OdsService) -> None:
    result = service.query("SELECT 'it''s a \"test\" ☕' AS msg", limit=None)
    assert result["rows"][0][0] == "it's a \"test\" ☕"


# ---------------------------------------------------------------------------
# 3. SQL 查询限制：拒绝非法输入与多语句
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1; SELECT 2",                    # 多语句
        "UPDATE lake.main.trips SET amount = 0",  # 写操作
        "DROP TABLE lake.main.trips",             # DDL
        "INSERT INTO lake.main.trips VALUES (1)",  # DML
        "SELECT 1); DROP TABLE x; --",            # 注入式输入
        "",                                       # 空输入
    ],
)
def test_query_rejects_invalid_sql(service: OdsService, sql: str) -> None:
    with pytest.raises(ServiceError):
        service.query(sql)


def test_query_allows_select_and_cte(service: OdsService) -> None:
    assert validate_readonly_sql("SELECT 1") == "SELECT 1"
    cleaned = validate_readonly_sql(
        "WITH t AS (SELECT 1 AS x) SELECT * FROM t;"  # 尾分号应被剥离
    )
    assert not cleaned.endswith(";")
    assert service.query(cleaned, limit=None)["rows"] == [[1]]


# ---------------------------------------------------------------------------
# 4. 查询预览限制：正确构造 LIMIT
# ---------------------------------------------------------------------------
def test_query_preview_limit(service: OdsService) -> None:
    service.engine.execute(
        "CREATE OR REPLACE TABLE t_numbers AS SELECT unnest(range(50)) AS v"
    )
    preview = service.query("SELECT * FROM t_numbers", limit=5)
    assert preview["row_count"] == 5
    full = service.query("SELECT * FROM t_numbers", limit=None)
    assert full["row_count"] == 50


# ---------------------------------------------------------------------------
# 5. Snapshot ID：保留大整数精度
# ---------------------------------------------------------------------------
def test_snapshot_ids_keep_integer_precision(service: OdsService) -> None:
    service.engine.run_demo()
    snaps = service.snapshots()
    assert snaps, "应当至少有一个快照"
    for snap in snaps:
        sid = snap["snapshot_id"]
        assert isinstance(sid, int) and not isinstance(sid, bool)
        # JSON 往返后仍为精确整数（不允许偷偷变成 float）
        assert json.loads(json.dumps(sid)) == sid


# ---------------------------------------------------------------------------
# 6. Serial Queue：失败任务不影响后续任务
# ---------------------------------------------------------------------------
def test_failed_task_does_not_break_following_tasks(service: OdsService) -> None:
    with pytest.raises(ServiceError):
        service.query("SELECT * FROM no_such_table")      # 失败任务
    result = service.query("SELECT 41 + 1 AS answer")     # 后续任务仍正常
    assert result["rows"] == [[42]]


# ---------------------------------------------------------------------------
# 7. DuckLake 持久化：重启（新引擎实例）后数据一致
# ---------------------------------------------------------------------------
def test_ducklake_persistence_across_engines(tmp_workspace: Workspace) -> None:
    with OdsService(tmp_workspace) as first:
        # 建表走引擎层（service.query 只放行只读 SQL），且必须带 lake.main. 前缀，
        # 否则会建到 DuckDB 的内存库而不是 DuckLake 里
        first.engine.execute(
            "CREATE OR REPLACE TABLE lake.main.t_keep AS SELECT 7 AS v"
        )

    with OdsService(tmp_workspace) as second:  # 全新的引擎实例（模拟重启）
        assert second.query("SELECT v FROM lake.main.t_keep", limit=None)["rows"] == [[7]]


# ---------------------------------------------------------------------------
# 8. Time Travel：正确查询历史记录
# ---------------------------------------------------------------------------
def test_time_travel_returns_historical_row(service: OdsService) -> None:
    demo = service.demo()
    assert demo["row_at_create_snapshot"] == [[1, 10]]  # 旧版本
    assert demo["row_after_update"] == [[1, 25]]        # 更新后

    # 快照 0 是湖的初始空状态，建表产生的快照才是可查询的历史版本
    old_row = service.history(
        demo["create_snapshot_id"], table="lake.main.lesson1_demo"
    )
    assert old_row["rows"] == [[1, 10]]


# ---------------------------------------------------------------------------
# 9. 事务回滚：不发布回滚的数据
# ---------------------------------------------------------------------------
def test_rollback_does_not_publish(service: OdsService) -> None:
    demo = service.demo()
    assert demo["row_after_rollback"] == [[1, 25]]  # 不是被回滚的 999


# ---------------------------------------------------------------------------
# 10. NYC 数据导入：原始数据与 Lakehouse 结果一致
# ---------------------------------------------------------------------------
def test_nyc_import_consistency(service: OdsService, real_data_file) -> None:
    result = service.import_trips(source=real_data_file)
    assert result["rows"] == 2_964_624

    src = real_data_file.resolve().as_posix()
    con = duckdb.connect()
    expected = con.execute(
        f"SELECT COUNT(*), SUM(CAST(total_amount AS DECIMAL(18,2))) "
        f"FROM read_parquet('{src}')"
    ).fetchone()
    actual = service.query(
        "SELECT COUNT(*), SUM(CAST(total_amount AS DECIMAL(18,2))) "
        "FROM lake.main.trips",
        limit=None,
    )
    assert actual["rows"][0][0] == expected[0]
    assert float(actual["rows"][0][1]) == float(expected[1])
    con.close()


def test_import_requires_data_file(service: OdsService) -> None:
    if service._ws.raw_data_file.exists():
        pytest.skip("本机已存在真实数据，跳过'缺失文件'场景")
    with pytest.raises(Exception, match="ods download"):
        service.import_trips()


def test_download_skips_existing_file(tmp_workspace: Workspace) -> None:
    tmp_workspace.raw_data_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_workspace.raw_data_file.write_bytes(b"placeholder")
    result = download_raw_data(tmp_workspace, quiet=True)
    assert result["status"] == "exists"
