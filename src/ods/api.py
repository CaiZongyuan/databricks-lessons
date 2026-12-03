"""HTTP API（FastAPI）：把统一应用服务暴露成接口。

| Method | Endpoint            | 职责                         |
| ------ | ------------------- | ---------------------------- |
| GET    | /api/status         | 查看 Workspace 状态与数据表   |
| POST   | /api/import         | 导入固定 NYC 数据源           |
| POST   | /api/query          | 执行 SELECT 查询（只读防护）  |
| GET    | /api/snapshots      | 查询历史快照                  |
| GET    | /api/history/{id}   | 预览指定快照中的 Taxi 表      |
| POST   | /api/demo           | 验证更新、历史查询与回滚      |

后续 Web UI、CLI、MCP Server、Agent Tools 都应复用同一个 OdsService，
而不是各自直连 DuckDB。
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from . import __version__
from .service import OdsService, ServiceError
from .workspace import discover_workspace


class QueryBody(BaseModel):
    sql: str = Field(..., description="只读 SQL（SELECT / WITH 开头）")
    limit: int | None = Field(
        default=200, ge=1, le=10_000, description="预览行数上限；null 表示不限制"
    )


def create_app(service: OdsService | None = None) -> FastAPI:
    svc = service or OdsService(discover_workspace())
    app = FastAPI(
        title="Open Data Studio",
        description="本地优先的开放 Lakehouse 工作空间（课程 v0.1）",
        version=__version__,
    )

    @app.get("/api/status")
    def status() -> dict:
        return svc.status()

    @app.post("/api/import")
    def import_trips() -> dict:
        try:
            return svc.import_trips()
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @app.post("/api/query")
    def query(body: QueryBody) -> dict:
        try:
            return svc.query(body.sql, limit=body.limit)
        except ServiceError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"SQL 执行失败：{e}") from e

    @app.get("/api/snapshots")
    def snapshots() -> list[dict]:
        try:
            return svc.snapshots()
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @app.get("/api/history/{snapshot_id}")
    def history(
        snapshot_id: int,
        table: str = Query(default="lake.main.trips", description="要预览的湖表"),
    ) -> dict:
        try:
            return svc.history(snapshot_id, table=table)
        except ServiceError as e:
            raise HTTPException(status_code=404, detail=str(e)) from e
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @app.post("/api/demo")
    def demo() -> dict:
        try:
            return svc.demo()
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    return app


def serve(host: str = "127.0.0.1", port: int = 4310) -> None:
    """启动 HTTP 服务（默认 127.0.0.1:4310，仅限本地可信环境使用）。"""
    import uvicorn

    uvicorn.run(create_app(), host=host, port=port, log_level="info")
