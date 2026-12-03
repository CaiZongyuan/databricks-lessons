"""HTTP API 层测试：验证统一服务接口的正确暴露。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ods.api import create_app
from ods.service import OdsService


@pytest.fixture()
def client(service: OdsService) -> TestClient:
    return TestClient(create_app(service))


def test_status_ok(client: TestClient) -> None:
    resp = client.get("/api/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["raw_data_ready"] in (True, False)
    assert isinstance(body["tables"], list)


def test_query_ok_and_rejected(client: TestClient) -> None:
    resp = client.post("/api/query", json={"sql": "SELECT 1 + 1 AS two", "limit": 10})
    assert resp.status_code == 200
    assert resp.json()["rows"] == [[2]]

    resp = client.post("/api/query", json={"sql": "SELECT 1; DROP TABLE x"})
    assert resp.status_code == 400
    assert "多条语句" in resp.json()["detail"]

    resp = client.post("/api/query", json={"sql": "DROP TABLE lake.main.trips"})
    assert resp.status_code == 400


def test_demo_snapshots_and_history(client: TestClient) -> None:
    demo = client.post("/api/demo").json()
    assert demo["row_at_create_snapshot"] == [[1, 10]]
    assert demo["row_after_update"] == [[1, 25]]
    assert demo["row_after_rollback"] == [[1, 25]]

    snaps = client.get("/api/snapshots")
    assert snaps.status_code == 200
    assert isinstance(snaps.json(), list)

    # 快照列表按 ID 降序，第一个是最新快照
    latest = snaps.json()[0]["snapshot_id"]
    resp = client.get(
        f"/api/history/{latest}", params={"table": "lake.main.lesson1_demo"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["columns"] == ["id", "amount"]
    assert body["rows"] == [[1, 25]]


def test_history_unknown_table_returns_404(client: TestClient) -> None:
    # 临时工作空间中没有导入 trips 表
    resp = client.get("/api/history/999999")
    assert resp.status_code == 404
