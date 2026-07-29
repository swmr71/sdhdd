"""ログ機能を提供するモジュール。"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path


def setup_logger(log_directory: Path) -> logging.Logger:
    """ログディレクトリを作成し、ロガーを初期化する。"""
    log_directory.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_directory / f"sdhdd_{timestamp}.log"

    logger = logging.getLogger("sdhdd")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    # 既存ハンドラをクリア（再初期化に備える）
    logger.handlers.clear()

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    logger.info("=== sdhdd 起動 ===")
    logger.info("ログファイル: %s", log_file)

    return logger
