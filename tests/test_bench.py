"""Benchmark 模块测试：用小规模合成数据验证流程与一致性校验。"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ods.bench import run_benchmark  # noqa: E402
from ods.workspace import Workspace  # noqa: E402


@pytest.fixture()
def tiny_parquet(tmp_path: Path) -> Path:
    """生成 2000 行合成 NYC 结构数据，供小规模基准流程测试。"""
    path = tmp_path / "tiny_yellow_tripdata.parquet"
    con = duckdb.connect()
    con.execute(
        f"""
        COPY (
            SELECT
                (i % 5 + 1) * 50 AS PULocationID,
                TIMESTAMP '2024-01-15 08:00:00' + INTERVAL (i % 20) MINUTE
                    AS tpep_pickup_datetime,
                (i % 10) * 1.5 AS trip_distance,
                10.0 + (i % 7) AS total_amount
            FROM range(2000) AS t(i)
        ) TO '{path.as_posix()}' (FORMAT PARQUET)
        """
    )
    con.close()
    return path


def test_run_benchmark_on_tiny_data(tmp_workspace: Workspace, tiny_parquet: Path) -> None:
    result = run_benchmark(tmp_workspace, runs=2, warmup=1, source=tiny_parquet)

    # 一致性校验通过
    assert result["consistency"] == {"workload_a": True, "workload_b": True}

    # 三种数据源都有计时结果
    for label in ("workload_a", "workload_b"):
        for source in ("csv", "parquet", "ducklake"):
            assert result["workloads"][label][source]["runs"] == 2

    # 结果文件已写入工作空间根目录
    output = Path(result["output_file"])
    assert output.exists()
    assert output.name == "benchmark-results.json"

    # 临时 CSV 投影已清理
    assert not (tmp_workspace.data_dir / "bench_trips_projection.csv").exists()
