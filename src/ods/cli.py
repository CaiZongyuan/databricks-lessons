"""ODS 命令行入口：`uv run ods <command>`。

常用命令：
    ods init            初始化工作空间（幂等）
    ods download        下载数据集（已存在则跳过）
    ods status          查看工作空间状态与数据表
    ods import          导入 NYC 数据为湖表
    ods query "SQL"     执行只读查询
    ods snapshots       查看所有快照
    ods history <id>    预览指定快照的数据
    ods demo            运行更新 / 历史 / 回滚演示
    ods serve           启动 HTTP API（127.0.0.1:4310）
    ods bench           运行 CSV / Parquet / DuckLake 基准测试
"""

from __future__ import annotations

import argparse
import json
import sys

from .bench import run_benchmark
from .service import OdsService, ServiceError
from .workspace import discover_workspace, download_raw_data


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ods",
        description="Open Data Studio v0.1 —— 本地 Lakehouse 工作空间",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="初始化工作空间（幂等）")
    sub.add_parser("download", help="下载数据集（约 50 MB，已存在则跳过）")
    sub.add_parser("status", help="查看工作空间状态与数据表")
    sub.add_parser("import", help="导入 NYC 数据为湖表 lake.main.trips")

    p_query = sub.add_parser("query", help="执行只读查询")
    p_query.add_argument("sql", help="SELECT / WITH 开头的查询语句")
    p_query.add_argument("--limit", type=int, default=200, help="预览行数上限")

    sub.add_parser("snapshots", help="查看所有快照")

    p_history = sub.add_parser("history", help="预览指定快照中的 trips 表")
    p_history.add_argument("snapshot_id", type=int, help="快照 ID（见 ods snapshots）")
    p_history.add_argument("--limit", type=int, default=20, help="返回行数")

    sub.add_parser("demo", help="运行更新 / 历史查询 / 回滚演示")

    p_serve = sub.add_parser("serve", help="启动 HTTP API 服务")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=4310)

    p_bench = sub.add_parser("bench", help="CSV / Parquet / DuckLake 基准测试")
    p_bench.add_argument("--runs", type=int, default=8, help="每组计时次数")
    p_bench.add_argument("--warmup", type=int, default=2, help="每组预热次数")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        if args.command == "init":
            _print(OdsService(discover_workspace()).init())
            return 0

        if args.command == "download":
            _print(download_raw_data(discover_workspace()))
            return 0

        if args.command == "bench":
            result = run_benchmark(
                discover_workspace(), runs=args.runs, warmup=args.warmup
            )
            _print(result["summary"])
            print(f"\n完整结果已写入：{result['output_file']}")
            return 0

        if args.command == "serve":
            from .api import serve

            serve(host=args.host, port=args.port)
            return 0

        # 其余命令都需要已初始化的工作空间
        with OdsService(discover_workspace()) as svc:
            if args.command == "status":
                _print(svc.status())
            elif args.command == "import":
                _print(svc.import_trips())
            elif args.command == "query":
                _print(svc.query(args.sql, limit=args.limit))
            elif args.command == "snapshots":
                _print(svc.snapshots())
            elif args.command == "history":
                _print(svc.history(args.snapshot_id, limit=args.limit))
            elif args.command == "demo":
                _print(svc.demo())
        return 0

    except ServiceError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"失败：{e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
