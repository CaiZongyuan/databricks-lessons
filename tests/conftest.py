"""pytest 公共夹具：每个测试用例使用独立的临时工作空间，互不污染。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# 让测试可以直接 import src/ 下的包（不依赖安装方式）
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ods.service import OdsService  # noqa: E402
from ods.workspace import Workspace, init_workspace  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_DATA_FILE = REPO_ROOT / ".data" / "yellow_tripdata_2024-01.parquet"


@pytest.fixture()
def tmp_workspace(tmp_path: Path) -> Workspace:
    ws = Workspace(root=tmp_path / "ws")
    init_workspace(ws)
    return ws


@pytest.fixture()
def service(tmp_workspace: Workspace) -> OdsService:
    with OdsService(tmp_workspace) as svc:
        svc.init()
        yield svc


@pytest.fixture(scope="session")
def real_data_file() -> Path:
    """真实 NYC 数据（本机已下载时才可用，否则跳过相关测试）。"""
    if not REAL_DATA_FILE.exists():
        pytest.skip("本地未下载 NYC 数据（.data/yellow_tripdata_2024-01.parquet）")
    return REAL_DATA_FILE
