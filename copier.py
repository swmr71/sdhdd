"""rsync を利用したコピー処理モジュール。"""

from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

# rsync --info=progress2 の出力例:
#      1,234,567  45%   12.34MB/s    0:00:12
PROGRESS_RE = re.compile(
    r"^\s*(?P<bytes>[\d,]+)\s+(?P<percent>\d+)%\s+(?P<speed>[\d.]+\S*/s)\s+(?P<eta>[\d:]+)"
)


@dataclass
class CopyResult:
    success: bool
    error_message: str = ""


@dataclass
class CopyProgress:
    transferred_bytes: int
    percent: int
    speed: str
    eta: str


class Copier:
    """rsync によるファイルコピーを実行するクラス。"""

    def __init__(self, logger: logging.Logger) -> None:
        self.logger = logger

    def copy(
        self,
        source: Path,
        destination: Path,
        total_bytes: int,
        on_progress: Optional[Callable[[CopyProgress], None]] = None,
    ) -> CopyResult:
        """rsync でコピーを実行する。"""
        destination.mkdir(parents=True, exist_ok=True)

        source_str = str(source)
        if not source_str.endswith("/"):
            source_str += "/"

        cmd = [
            "rsync",
            "-a",
            "--info=progress2",
            "--no-inc-recursive",
            source_str,
            str(destination),
        ]

        self.logger.info("rsync コピー開始: %s -> %s", source_str, destination)
        self.logger.debug("実行コマンド: %s", " ".join(cmd))

        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except FileNotFoundError as exc:
            msg = "rsync コマンドが見つかりません。インストールされているか確認してください。"
            self.logger.error(msg)
            return CopyResult(success=False, error_message=msg)

        assert process.stdout is not None
        last_line = ""
        for line in process.stdout:
            last_line = line.strip()
            match = PROGRESS_RE.search(line)
            if match and on_progress:
                transferred = int(match.group("bytes").replace(",", ""))
                on_progress(
                    CopyProgress(
                        transferred_bytes=transferred,
                        percent=int(match.group("percent")),
                        speed=match.group("speed"),
                        eta=match.group("eta"),
                    )
                )
            else:
                self.logger.debug("rsync: %s", line.strip())

        returncode = process.wait()

        if returncode != 0:
            msg = f"rsync がエラーコード {returncode} で終了しました: {last_line}"
            self.logger.error(msg)
            return CopyResult(success=False, error_message=msg)

        self.logger.info("rsync コピー完了")
        return CopyResult(success=True)
