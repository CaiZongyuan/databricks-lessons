"""工作空间（Workspace）：ODS 的文件原生配置与路径管理。

设计原则（对应课程材料 "Workspace = File-native JSON"）：
- 工作空间就是一个普通目录 + 一个 JSON 配置文件，不引入额外服务；
- `init` 是幂等的：重复执行不会覆盖已有配置。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

CONFIG_FILE_NAME = "ods-workspace.json"
RAW_DATA_FILE_NAME = "yellow_tripdata_2024-01.parquet"

# NYC TLC 官方数据源（CloudFront CDN），与 lesson1.ipynb 保持一致
DOWNLOAD_URL = (
    "https://d37ci6vzuychsu.cloudfront.net"
    "/trip-data/yellow_tripdata_2024-01.parquet"
)


class WorkspaceError(RuntimeError):
    """工作空间相关错误。"""


@dataclass(frozen=True)
class Workspace:
    """一个 ODS 工作空间，本质上是"项目根目录 + 约定的相对路径"。"""

    root: Path

    # ---- 约定的目录布局 -------------------------------------------------
    @property
    def data_dir(self) -> Path:
        """原始数据与湖文件统一放在 .data/ 下。"""
        return self.root / ".data"

    @property
    def raw_data_file(self) -> Path:
        return self.data_dir / RAW_DATA_FILE_NAME

    @property
    def lake_dir(self) -> Path:
        return self.data_dir / "lake"

    @property
    def lake_metadata_path(self) -> Path:
        """DuckLake 元数据文件（本身就是个 DuckDB 数据库）。"""
        return self.lake_dir / "metadata.ducklake"

    @property
    def lake_files_dir(self) -> Path:
        """DuckLake 数据 Parquet 文件的存放目录。"""
        return self.lake_dir / "files"

    @property
    def config_path(self) -> Path:
        return self.root / CONFIG_FILE_NAME

    # ---------------------------------------------------------------------
    def ensure_dirs(self) -> None:
        """确保目录存在（DuckLake 的元数据文件要求父目录必须已存在）。"""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.lake_files_dir.mkdir(parents=True, exist_ok=True)

    def load_config(self) -> dict:
        if not self.config_path.exists():
            raise WorkspaceError(
                f"工作空间尚未初始化：找不到 {self.config_path}，请先执行 `ods init`"
            )
        return json.loads(self.config_path.read_text(encoding="utf-8"))


def discover_workspace() -> Workspace:
    """定位工作空间根目录：环境变量 > 向上查找 pyproject.toml > 当前目录。"""
    env = os.environ.get("ODS_WORKSPACE")
    if env:
        return Workspace(root=Path(env).expanduser().resolve())

    # 从当前目录向上查找项目根（以 pyproject.toml 为标志）
    for candidate in [Path.cwd(), *Path.cwd().parents]:
        if (candidate / "pyproject.toml").exists():
            return Workspace(root=candidate)

    return Workspace(root=Path.cwd().resolve())


def init_workspace(ws: Workspace) -> dict:
    """初始化工作空间。幂等：已存在配置时原样返回，不做任何覆盖。"""
    if ws.config_path.exists():
        return {"workspace": str(ws.root), "status": "exists",
                "config": ws.load_config()}

    ws.ensure_dirs()
    config = {
        "name": ws.root.name,
        "version": "0.1.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "layout": {
            "data": ".data",
            "lake_metadata": ".data/lake/metadata.ducklake",
            "lake_files": ".data/lake/files",
        },
    }
    ws.config_path.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return {"workspace": str(ws.root), "status": "created", "config": config}


def download_raw_data(ws: Workspace, quiet: bool = False) -> dict:
    """下载数据集（约 50 MB）。已存在时跳过，保证可重复执行。"""
    from urllib.request import Request, urlopen

    target = ws.raw_data_file
    if target.exists():
        if not quiet:
            print(f"数据文件已存在，跳过下载：{target.resolve()}")
        return {"file": str(target), "status": "exists"}

    ws.ensure_dirs()
    if not quiet:
        print(f"开始下载：{DOWNLOAD_URL}")

    req = Request(DOWNLOAD_URL, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urlopen(req, timeout=60) as resp, open(target, "wb") as f:
            total = int(resp.headers.get("Content-Length", 0))
            received = 0
            while chunk := resp.read(1 << 20):  # 每次读 1 MB
                f.write(chunk)
                received += len(chunk)
                if total and not quiet:
                    print(f"\r下载进度：{received / total:6.1%}", end="")
    except Exception as e:  # 清理下载不完整的残留文件
        target.unlink(missing_ok=True)
        raise WorkspaceError(
            "下载失败：请配置代理后重试，或从官方页面手动下载 "
            f"{RAW_DATA_FILE_NAME} 放入 {ws.data_dir} 目录"
        ) from e

    size_mb = target.stat().st_size / 1024**2
    if not quiet:
        print(f"\n下载完成：{target.resolve()} ({size_mb:.1f} MB)")
    return {"file": str(target), "status": "downloaded", "size_mb": round(size_mb, 1)}
