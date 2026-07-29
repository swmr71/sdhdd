"""SDカードのフォーマットを行うモジュール。

検証成功時のみ呼び出されることを前提とする（安全性の要）。
"""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass

from utils import is_system_disk


class FormatSafetyError(Exception):
    """フォーマット前の安全チェックに失敗した場合の例外。"""


@dataclass
class FormatResult:
    success: bool
    error_message: str = ""


FS_COMMANDS = {
    "exfat": ["mkfs.exfat"],
    "fat32": ["mkfs.vfat", "-F", "32"],
}


class Formatter:
    """パーティションのフォーマットを実行するクラス。"""

    def __init__(self, logger: logging.Logger) -> None:
        self.logger = logger

    def _safety_check(self, device_path: str) -> None:
        if is_system_disk(device_path):
            raise FormatSafetyError(
                f"安全確認: {device_path} はシステムディスク上にあるため、フォーマットを中止しました。"
            )
        if not device_path.startswith("/dev/"):
            raise FormatSafetyError(f"不正なデバイスパスです: {device_path}")

    def format(self, device_path: str, filesystem: str, label: str = "SDHDD") -> FormatResult:
        """指定パーティションを指定ファイルシステムでフォーマットする。

        呼び出し元は「検証成功時のみ」このメソッドを呼ぶこと。
        """
        try:
            self._safety_check(device_path)
        except FormatSafetyError as exc:
            self.logger.error(str(exc))
            return FormatResult(success=False, error_message=str(exc))

        if filesystem not in FS_COMMANDS:
            msg = f"未対応のファイルシステムです: {filesystem}"
            self.logger.error(msg)
            return FormatResult(success=False, error_message=msg)

        base_cmd = FS_COMMANDS[filesystem]
        cmd = [*base_cmd, "-n", label, device_path] if filesystem == "fat32" else [
            *base_cmd, "-n", label, device_path
        ]

        self.logger.info("フォーマット開始: %s (%s)", device_path, filesystem)
        self.logger.debug("実行コマンド: %s", " ".join(cmd))

        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=120
            )
        except FileNotFoundError:
            msg = (
                f"{base_cmd[0]} コマンドが見つかりません。"
                f"パッケージ (exfatprogs / dosfstools) をインストールしてください。"
            )
            self.logger.error(msg)
            return FormatResult(success=False, error_message=msg)
        except subprocess.TimeoutExpired:
            msg = "フォーマット処理がタイムアウトしました。"
            self.logger.error(msg)
            return FormatResult(success=False, error_message=msg)

        if result.returncode != 0:
            msg = f"フォーマット失敗: {result.stderr.strip()}"
            self.logger.error(msg)
            return FormatResult(success=False, error_message=msg)

        self.logger.info("フォーマット完了: %s", device_path)
        return FormatResult(success=True)
