"""設定ファイル(config.yaml)の読み込みと管理を行うモジュール。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONFIG_PATHS = [
    Path.cwd() / "config.yaml",
    Path.home() / ".config" / "sdhdd" / "config.yaml",
    Path("/etc/sdhdd/config.yaml"),
]

DEFAULT_CONFIG: dict[str, Any] = {
    "destination": "/mnt/HDD/Backup",
    "filesystem": "exfat",
    "verify": True,
    "log_directory": "~/.local/share/sdhdd/logs",
    "beep": True,
    # 追加設定（イベント名やカメラ名でサブフォルダを分けたい場合に利用）
    "event_name": "",
    "camera_name": "",
    # SD検出のための最小/最大容量フィルタ（GB）。USB HDD/SSDの誤検出防止に使用。
    "min_capacity_gb": 0.5,
    "max_capacity_gb": 512,
    # 除外するデバイスパス（システムディスクなど）
    "excluded_devices": ["/dev/sda", "/dev/nvme0n1"],
}


class ConfigError(Exception):
    """設定ファイル関連のエラー。"""


@dataclass
class Config:
    """アプリケーション設定を保持するデータクラス。"""

    destination: str
    filesystem: str
    verify: bool
    log_directory: str
    beep: bool
    event_name: str
    camera_name: str
    min_capacity_gb: float
    max_capacity_gb: float
    excluded_devices: list[str]

    @property
    def destination_path(self) -> Path:
        return Path(self.destination).expanduser()

    @property
    def log_directory_path(self) -> Path:
        return Path(self.log_directory).expanduser()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Config":
        merged = {**DEFAULT_CONFIG, **data}
        if merged["filesystem"] not in ("exfat", "fat32"):
            raise ConfigError(
                f"未対応のファイルシステムです: {merged['filesystem']} "
                "(exfat または fat32 を指定してください)"
            )
        return cls(
            destination=str(merged["destination"]),
            filesystem=str(merged["filesystem"]),
            verify=bool(merged["verify"]),
            log_directory=str(merged["log_directory"]),
            beep=bool(merged["beep"]),
            event_name=str(merged.get("event_name", "")),
            camera_name=str(merged.get("camera_name", "")),
            min_capacity_gb=float(merged.get("min_capacity_gb", 0.5)),
            max_capacity_gb=float(merged.get("max_capacity_gb", 512)),
            excluded_devices=list(merged.get("excluded_devices", [])),
        )


def load_config(explicit_path: str | None = None) -> Config:
    """設定ファイルを読み込む。

    explicit_path が指定されればそれを優先し、なければ既定の探索パスを順に確認する。
    どこにも見つからない場合はデフォルト設定を使用する。
    """
    candidates: list[Path]
    if explicit_path:
        candidates = [Path(explicit_path).expanduser()]
    else:
        candidates = DEFAULT_CONFIG_PATHS

    for path in candidates:
        if path.is_file():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
            except yaml.YAMLError as exc:
                raise ConfigError(f"設定ファイルの解析に失敗しました ({path}): {exc}") from exc
            if not isinstance(data, dict):
                raise ConfigError(f"設定ファイルの形式が不正です: {path}")
            return Config.from_dict(data)

    if explicit_path:
        raise ConfigError(f"指定された設定ファイルが見つかりません: {explicit_path}")

    # 設定ファイルが見つからない場合はデフォルト値で動作させる
    return Config.from_dict({})


def is_root() -> bool:
    """root権限で実行されているかを確認する。"""
    return os.geteuid() == 0
