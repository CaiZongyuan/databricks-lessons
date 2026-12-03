"""基准测试：同一份数据，三种访问方式（CSV / Parquet / DuckLake）。

课程设计（第一课 Part 9）：
- 计算引擎固定为 DuckDB，控制"计算系统"这个变量，只比较数据访问方式；
- 先验证三个数据源的聚合结果完全一致，然后才进行计时；
- Workload A：全量聚合（扫描 + 聚合性能）
- Workload B：选择性过滤（过滤下推、统计信息与文件组织的影响）
- 记录 Median、P95、导入耗时与文件大小，保存到 benchmark-results.json。

边界说明：这是单机、预热缓存条件下的比较，不等于冷启动测试或分布式性能测试；
CSV 是同一原始数据的四列投影，其文件大小不能与完整 Parquet 直接比较。
"""

from __future__ import annotations

import hashlib
import json
import platform
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from .engine import DuckLakeEngine
from .workspace import Workspace

# Workload A：全量聚合 —— 目标是测试扫描与聚合性能
WORKLOAD_A = """
SELECT
    PULocationID,
    COUNT(*) AS n,
    SUM(CAST(total_amount AS DECIMAL(18,2))) AS amount
FROM {source}
GROUP BY PULocationID
ORDER BY PULocationID
"""

# Workload B：选择性过滤 —— 观察过滤下推、统计信息与文件组织的影响
WORKLOAD_B = """
SELECT
    PULocationID,
    COUNT(*) AS n,
    SUM(CAST(total_amount AS DECIMAL(18,2))) AS amount
FROM {source}
WHERE tpep_pickup_datetime >= '2024-01-15'
  AND tpep_pickup_datetime < '2024-01-16'
  AND trip_distance > 5
GROUP BY PULocationID
ORDER BY PULocationID
"""

SOURCES = {
    # source 别名 -> FROM 子句
    "csv": "read_csv('{csv}')",
    "parquet": "read_parquet('{parquet}')",
    "ducklake": "lake.main.trips",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _timed_stats(seconds_list: list[float]) -> dict:
    ordered = sorted(seconds_list)
    p95_index = max(0, int(round(0.95 * len(ordered))) - 1)
    return {
        "runs": len(seconds_list),
        "median_ms": round(statistics.median(seconds_list) * 1000, 1),
        "p95_ms": round(ordered[p95_index] * 1000, 1),
        "min_ms": round(ordered[0] * 1000, 1),
        "max_ms": round(ordered[-1] * 1000, 1),
    }


def _dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def run_benchmark(
    ws: Workspace,
    runs: int = 8,
    warmup: int = 2,
    source: Path | None = None,
) -> dict:
    """运行完整基准测试，结果写入工作空间根目录的 benchmark-results.json。"""
    parquet = (source or ws.raw_data_file).resolve()
    if not parquet.exists():
        raise FileNotFoundError(
            f"找不到原始数据：{parquet}（先执行 `ods download`）"
        )

    engine = DuckLakeEngine(ws)
    con: duckdb.DuckDBPyConnection = engine._con  # benchmark 直接使用同一连接
    csv_path = ws.data_dir / "bench_trips_projection.csv"

    try:
        # ---- 1. 生成 CSV 投影（同一原始数据的四列投影）--------------------
        started = datetime.now()
        con.execute(
            f"COPY (SELECT PULocationID, tpep_pickup_datetime, trip_distance, "
            f"total_amount FROM read_parquet('{parquet.as_posix()}')) "
            f"TO '{csv_path.as_posix()}' (HEADER, DELIMITER ',')"
        )
        csv_generate_seconds = (datetime.now() - started).total_seconds()

        # ---- 2. 导入 DuckLake（CTAS）并计时 ------------------------------
        started = datetime.now()
        con.execute(
            f"CREATE OR REPLACE TABLE lake.main.trips AS "
            f"SELECT * FROM read_parquet('{parquet.as_posix()}')"
        )
        ducklake_import_seconds = (datetime.now() - started).total_seconds()

        # ---- 3. 一致性验证：三个数据源的聚合结果必须完全一致 --------------
        sources_sql = {
            name: tpl.format(csv=csv_path.as_posix(), parquet=parquet.as_posix())
            for name, tpl in SOURCES.items()
        }
        consistency: dict[str, bool] = {}
        for label, workload in (("workload_a", WORKLOAD_A), ("workload_b", WORKLOAD_B)):
            results = {
                name: con.sql(workload.format(source=sql)).fetchall()
                for name, sql in sources_sql.items()
            }
            reference = results["parquet"]
            consistency[label] = all(r == reference for r in results.values())
            if not consistency[label]:
                raise RuntimeError(f"{label} 三个数据源的聚合结果不一致，终止计时")

        # ---- 4. 预热后交替计时 -------------------------------------------
        timings: dict[str, dict[str, list[float]]] = {
            label: {name: [] for name in sources_sql}
            for label in ("workload_a", "workload_b")
        }
        for i in range(warmup + runs):
            for label, workload in (("workload_a", WORKLOAD_A), ("workload_b", WORKLOAD_B)):
                for name, sql in sources_sql.items():
                    if i < warmup:
                        con.sql(workload.format(source=sql)).fetchall()
                        continue
                    tick = datetime.now()
                    con.sql(workload.format(source=sql)).fetchall()
                    timings[label][name].append(
                        (datetime.now() - tick).total_seconds()
                    )

        # ---- 5. 汇总结果 --------------------------------------------------
        lake_files_bytes = _dir_size(ws.lake_files_dir)
        meta = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "python": sys.version.split()[0],
            "duckdb": duckdb.__version__,
            "platform": platform.platform(),
            "cpu_count": __import__("os").cpu_count(),
            "threads": 4,
            "memory_limit": "1GB",
            "runs": runs,
            "warmup": warmup,
            "source_file": {
                "name": parquet.name,
                "size_bytes": parquet.stat().st_size,
                "sha256": _sha256(parquet),
            },
        }
        files = {
            "parquet_bytes": parquet.stat().st_size,
            "csv_projection_bytes": csv_path.stat().st_size,
            "ducklake_data_files_bytes": lake_files_bytes,
            "csv_generate_seconds": round(csv_generate_seconds, 3),
            "ducklake_import_seconds": round(ducklake_import_seconds, 3),
        }
        workloads = {
            label: {
                name: _timed_stats(times)
                for name, times in timings[label].items()
            }
            for label in ("workload_a", "workload_b")
        }
        summary = {
            "import": {
                "ducklake_import_seconds": files["ducklake_import_seconds"],
                "csv_generate_seconds": files["csv_generate_seconds"],
            },
            "workload_a_median_ms": {
                name: workloads["workload_a"][name]["median_ms"]
                for name in sources_sql
            },
            "workload_b_median_ms": {
                name: workloads["workload_b"][name]["median_ms"]
                for name in sources_sql
            },
        }
        result = {
            "meta": meta,
            "files": files,
            "consistency": consistency,
            "workloads": workloads,
            "summary": summary,
            "note": (
                "单机预热条件下的比较；CSV 为四列投影，文件大小不可与完整 Parquet 直接比较。"
            ),
        }

        output_file = ws.root / "benchmark-results.json"
        output_file.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return {**result, "output_file": str(output_file)}
    finally:
        csv_path.unlink(missing_ok=True)  # 清理临时 CSV 投影
        engine.close()
