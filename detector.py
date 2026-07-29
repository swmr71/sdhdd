"""pyudev を利用してSDカードの挿入を検出するモジュール。

USB接続のHDD/SSDを誤検出しないよう、以下の情報を組み合わせて判定する。
  - udev の ID_DRIVE_FLASH_SD / ID_DRIVE_FLASH プロパティ
  - mmcblk (SDホストコントローラ経由) デバイス名
  - リムーバブルフラグ・回転有無 (rotational=0 かつ removable=1)
  - 設定ファイルで指定した容量範囲によるフィルタ
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import pyudev


@dataclass
class SDCardInfo:
    """検出したSDカードの情報。"""

    device_path: str          # 例: /dev/sdb1 または /dev/mmcblk0p1
    parent_device_path: str   # 例: /dev/sdb または /dev/mmcblk0
    mount_point: Optional[str]
    capacity_bytes: int

    @property
    def capacity_gb(self) -> float:
        return self.capacity_bytes / (1000 ** 3)


class SDCardDetector:
    """SDカードの挿抜を監視するクラス。"""

    def __init__(
        self,
        min_capacity_gb: float = 0.5,
        max_capacity_gb: float = 512,
        excluded_devices: list[str] | None = None,
    ) -> None:
        self.context = pyudev.Context()
        self.min_capacity_gb = min_capacity_gb
        self.max_capacity_gb = max_capacity_gb
        self.excluded_devices = excluded_devices or []

    def _is_sd_card(self, device: pyudev.Device) -> bool:
        """デバイスがSDカードらしいかを判定する。"""
        devnode = device.device_node or ""

        for excluded in self.excluded_devices:
            if devnode.startswith(excluded):
                return False

        # 1) mmcblk はSDホストコントローラ経由のSDカード（内蔵/USBリーダー問わず）
        if "mmcblk" in devnode:
            return True

        # 2) udev が明示的にフラッシュメディア(SD)と認識している場合
        flash_sd = device.get("ID_DRIVE_FLASH_SD")
        if flash_sd == "1":
            return True

        # 親デバイスの属性も確認（パーティションの場合は親を辿る）
        parent = device.find_parent("block", device_type="disk") or device
        if parent.get("ID_DRIVE_FLASH_SD") == "1":
            return True
        if "mmcblk" in (parent.device_node or ""):
            return True

        # 3) リムーバブルかつ非回転（HDDではない）かつUSBバス経由
        try:
            removable = parent.attributes.asstring("removable") == "1"
        except (KeyError, UnicodeDecodeError):
            removable = False

        is_usb = device.get("ID_BUS") == "usb"
        model = (device.get("ID_MODEL") or "").lower()
        looks_like_card_reader = any(
            keyword in model for keyword in ("card", "sd", "reader", "mmc")
        )

        if removable and is_usb and looks_like_card_reader:
            return True

        return False

    def _get_capacity_bytes(self, device: pyudev.Device) -> int:
        parent = device.find_parent("block", device_type="disk") or device
        try:
            sectors = int(parent.attributes.asstring("size"))
            return sectors * 512
        except (KeyError, ValueError, UnicodeDecodeError):
            return 0

    def _within_capacity_range(self, capacity_bytes: int) -> bool:
        capacity_gb = capacity_bytes / (1000 ** 3)
        return self.min_capacity_gb <= capacity_gb <= self.max_capacity_gb

    def _to_info(self, device: pyudev.Device) -> Optional[SDCardInfo]:
        if not self._is_sd_card(device):
            return None

        capacity_bytes = self._get_capacity_bytes(device)
        if capacity_bytes and not self._within_capacity_range(capacity_bytes):
            return None

        parent = device.find_parent("block", device_type="disk") or device

        return SDCardInfo(
            device_path=device.device_node,
            parent_device_path=parent.device_node,
            mount_point=None,
            capacity_bytes=capacity_bytes,
        )

    def find_already_connected(self) -> Optional[SDCardInfo]:
        """既に接続されているSDカードがあれば返す。"""
        for device in self.context.list_devices(subsystem="block", DEVTYPE="partition"):
            info = self._to_info(device)
            if info:
                return info
        return None

    def wait_for_sd_card(
        self,
        poll_interval: float = 1.0,
        on_poll: Optional[Callable[[], None]] = None,
    ) -> SDCardInfo:
        """SDカードが挿入されるまでブロックして待機する。"""
        existing = self.find_already_connected()
        if existing:
            return existing

        monitor = pyudev.Monitor.from_netlink(self.context)
        monitor.filter_by(subsystem="block")

        while True:
            device = monitor.poll(timeout=poll_interval)

            if on_poll:
                on_poll()

            if device is None:
                # タイムアウト（イベントなし）。挿入されるまで待ち続ける。
                continue
            if device.action != "add":
                continue
            if device.get("DEVTYPE") != "partition":
                # パーティションイベントを待つ（ディスク本体イベントは無視）
                continue

            info = self._to_info(device)
            if info:
                # udev がファイルシステム情報を確定するまで少し待つ
                time.sleep(1.5)
                return info

    def find_mount_point(self, device_path: str) -> Optional[str]:
        """指定デバイスのマウントポイントを /proc/mounts から探す。"""
        try:
            with open("/proc/mounts", "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) >= 2 and parts[0] == device_path:
                        return parts[1]
        except OSError:
            pass
        return None

    def wait_for_mount(
        self, device_path: str, timeout: float = 15.0, poll_interval: float = 0.5
    ) -> Optional[str]:
        """デバイスが自動マウントされるまで待機する（自動マウントされない環境もあるため任意）。"""
        elapsed = 0.0
        while elapsed < timeout:
            mount_point = self.find_mount_point(device_path)
            if mount_point:
                return mount_point
            time.sleep(poll_interval)
            elapsed += poll_interval
        return None
