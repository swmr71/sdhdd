"""コピー後のデータ検証を行うモジュール。

rsync のチェックサム比較と同等の安全性を持たせるため、
コピー元・コピー先の対応するファイルについて SHA-256 ハッシュを比較する。
ファイル単位で進捗をコールバックできるため、UI側で正確な検証進捗バーを表示できる。
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

CHUNK_SIZE = 4 * 1024 * 1024  # 4MB


@dataclass
class VerifyResult:
    success: bool
    total_files: int
    mismatched_files: list[str] = field(default_factory=list)


def _sha256_of(path: Path) -> str:
    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK_SIZE):
            hasher.update(chunk)
    return hasher.hexdigest()


class Verifier:
    """コピー元とコピー先の内容を比較検証するクラス。"""

    def __init__(self, logger: logging.Logger) -> None:
        self.logger = logger

    def verify(
        self,
        source: Path,
        destination: Path,
        on_progress: Optional[Callable[[int, int], None]] = None,
    ) -> VerifyResult:
        """source 配下の全ファイルが destination に正しくコピーされているか検証する。"""
        source_files = [p for p in source.rglob("*") if p.is_file()]
        total = len(source_files)
        mismatched: list[str] = []

        self.logger.info("検証開始: 対象ファイル数 %d", total)

        for index, src_file in enumerate(source_files, start=1):
            rel_path = src_file.relative_to(source)
            dst_file = destination / rel_path

            ok = True
            reason = ""

            if not dst_file.is_file():
                ok = False
                reason = "コピー先にファイルが存在しません"
            else:
                try:
                    src_size = src_file.stat().st_size
                    dst_size = dst_file.stat().st_size
                    if src_size != dst_size:
                        ok = False
                        reason = f"サイズ不一致 (元:{src_size} 先:{dst_size})"
                    else:
                        src_hash = _sha256_of(src_file)
                        dst_hash = _sha256_of(dst_file)
                        if src_hash != dst_hash:
                            ok = False
                            reason = "チェックサム不一致"
                except OSError as exc:
                    ok = False
                    reason = f"読み込みエラー: {exc}"

            if not ok:
                self.logger.warning("検証NG: %s (%s)", rel_path, reason)
                mismatched.append(str(rel_path))
            else:
                self.logger.debug("検証OK: %s", rel_path)

            if on_progress:
                on_progress(index, total)

        success = len(mismatched) == 0
        if success:
            self.logger.info("検証成功: 全 %d ファイル一致", total)
        else:
            self.logger.error("検証失敗: %d 件不一致", len(mismatched))

        return VerifyResult(success=success, total_files=total, mismatched_files=mismatched)
