"""容量計算やディスク空き容量確認などの共通ユーティリティ。"""

from __future__ import annotations

import os
import shutil
from pathlib import Path


def format_bytes(num_bytes: float) -> str:
    """バイト数を人間に読みやすい単位(GB表記中心)に変換する。"""
    gb = num_bytes / (1000 ** 3)
    if gb >= 1:
        return f"{gb:.1f}GB"
    mb = num_bytes / (1000 ** 2)
    return f"{mb:.1f}MB"


def format_seconds(seconds: float) -> str:
    """秒数を「◯分◯秒」形式に変換する。"""
    seconds = int(max(seconds, 0))
    minutes, secs = divmod(seconds, 60)
    if minutes > 0:
        return f"{minutes}分{secs:02d}秒"
    return f"{secs}秒"


def get_directory_size(path: Path) -> int:
    """ディレクトリ配下の合計サイズ(バイト)を再帰的に計算する。"""
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            file_path = Path(root) / name
            try:
                total += file_path.stat().st_size
            except OSError:
                continue
    return total


def get_free_space(path: Path) -> int:
    """指定パスが存在するファイルシステムの空き容量(バイト)を返す。

    保存先ディレクトリがまだ存在しない場合は、存在する親ディレクトリを辿って確認する。
    """
    check_path = path
    while not check_path.exists():
        if check_path.parent == check_path:
            break
        check_path = check_path.parent
    usage = shutil.disk_usage(check_path)
    return usage.free


def is_system_disk(device_path: str) -> bool:
    """指定デバイスがシステム(root)を含むディスクかどうかを判定する。"""
    try:
        root_dev = os.stat("/").st_dev
        target_dev = os.stat(device_path).st_dev
        if root_dev == target_dev:
            return True
    except OSError:
        pass

    # マウント済みの / を含むデバイス名との単純な前方一致チェック（保険）
    try:
        with open("/proc/mounts", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2 and parts[1] == "/":
                    root_source = parts[0]
                    # /dev/sda2 のパーティション番号を除いた本体名で比較
                    if device_path.rstrip("0123456789") == root_source.rstrip("0123456789"):
                        return True
    except OSError:
        pass

    return False
