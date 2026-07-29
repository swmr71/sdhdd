#!/usr/bin/env python3
"""sdhdd: SDカード自動バックアップ & フォーマットツール。

SDカード挿入 -> HDDへコピー -> 内容検証 -> (成功時のみ)フォーマット
という一連の流れを自動化するCLIツール。
"""

from __future__ import annotations

import argparse
import signal
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from types import FrameType
from typing import Optional

import ui
from config import Config, ConfigError, is_root, load_config
from copier import Copier, CopyProgress
from detector import SDCardDetector, SDCardInfo
from formatter import Formatter
from logger import setup_logger
from utils import format_bytes, format_seconds, get_directory_size, get_free_space
from verifier import Verifier

EXIT_SAFE = 130  # Ctrl+C など安全終了時の終了コード


class GracefulExit(Exception):
    """Ctrl+C による安全終了を表す例外。"""


def _install_signal_handler() -> None:
    def handler(_signum: int, _frame: Optional[FrameType]) -> None:
        raise GracefulExit()

    signal.signal(signal.SIGINT, handler)


def _mount_source_if_needed(detector: SDCardDetector, info: SDCardInfo, logger) -> Path:
    """SDカードのマウントポイントを確認し、必要ならread-onlyでマウントする。"""
    mount_point = detector.find_mount_point(info.device_path)
    if mount_point:
        return Path(mount_point)

    ui.show_info("SDカードが自動マウントされていません。マウントを試みます...")
    mount_point = detector.wait_for_mount(info.device_path, timeout=5)
    if mount_point:
        return Path(mount_point)

    # 手動マウント（root権限が必要）
    if not is_root():
        raise RuntimeError(
            "SDカードが自動マウントされておらず、マウントには root 権限が必要です。"
            "sudo で実行するか、事前にマウントしてください。"
        )

    mount_dir = Path(f"/mnt/sdhdd_{Path(info.device_path).name}")
    mount_dir.mkdir(parents=True, exist_ok=True)
    logger.info("手動マウント: %s -> %s", info.device_path, mount_dir)
    result = subprocess.run(
        ["mount", "-o", "ro", info.device_path, str(mount_dir)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"マウントに失敗しました: {result.stderr.strip()}")
    return mount_dir


def _unmount(device_path: str, mount_point: Path, logger) -> None:
    logger.info("アンマウント: %s", mount_point)
    subprocess.run(["umount", str(mount_point)], capture_output=True, text=True)


def _build_destination(config: Config) -> Path:
    date_str = datetime.now().strftime("%Y-%m-%d")
    parts = [date_str]
    if config.event_name:
        parts.append(config.event_name)
    if config.camera_name:
        parts.append(config.camera_name)
    return config.destination_path / Path(*parts)


def run(config: Config, logger, dev_source: Optional[Path] = None) -> int:
    detector = SDCardDetector(
        min_capacity_gb=config.min_capacity_gb,
        max_capacity_gb=config.max_capacity_gb,
        excluded_devices=config.excluded_devices,
    )
    copier = Copier(logger)
    verifier = Verifier(logger)
    formatter = Formatter(logger)

    mount_point: Optional[Path] = None
    device_path: Optional[str] = None
    parent_device_path: Optional[str] = None

    if dev_source is not None:
        # --- 開発用モード: 実SDカードを使わず指定フォルダをソースとして扱う ---
        ui.show_warning(
            f"[開発モード] SDカード検出をスキップし、{dev_source} をソースとして使用します。"
            "フォーマットは実行されません。"
        )
        logger.warning("開発モード起動: dev_source=%s", dev_source)
        if not dev_source.is_dir():
            raise RuntimeError(f"--dev-source に指定したパスが存在しません: {dev_source}")
        source = dev_source
    else:
        ui.show_waiting()
        info = detector.wait_for_sd_card()

        ui.show_detected(info.device_path, info.capacity_gb)
        logger.info("SDカード検出: %s (%.1fGB)", info.device_path, info.capacity_gb)

        device_path = info.device_path
        parent_device_path = info.parent_device_path
        mount_point = _mount_source_if_needed(detector, info, logger)
        source = mount_point

    destination = _build_destination(config)

    # --- 容量確認 ---
    required_bytes = get_directory_size(source)
    free_bytes = get_free_space(config.destination_path)
    if required_bytes > free_bytes:
        ui.show_insufficient_space(
            required_bytes / (1000 ** 3), free_bytes / (1000 ** 3)
        )
        logger.error(
            "容量不足のため中止: 必要 %.1fGB, 空き %.1fGB",
            required_bytes / (1000 ** 3), free_bytes / (1000 ** 3),
        )
        return 1

    # --- コピー ---
    total_bytes = required_bytes or 1

    with ui.make_copy_progress() as progress:
        task = progress.add_task(
            "copy", total=total_bytes,
            transferred=format_bytes(0), total_str=format_bytes(total_bytes),
        )

        def on_copy_progress(p: CopyProgress) -> None:
            progress.update(
                task,
                completed=min(p.transferred_bytes, total_bytes),
                transferred=format_bytes(p.transferred_bytes),
            )

        copy_result = copier.copy(source, destination, total_bytes, on_copy_progress)

    if not copy_result.success:
        ui.show_copy_failed(copy_result.error_message)
        return 1

    # --- 検証 ---
    if config.verify:
        with ui.make_verify_progress() as progress:
            task = progress.add_task("verify", total=1)

            def on_verify_progress(done: int, total: int) -> None:
                progress.update(task, total=max(total, 1), completed=done)

            verify_result = verifier.verify(source, destination, on_verify_progress)

        if not verify_result.success:
            ui.show_verify_failed(verify_result.mismatched_files)
            return 1
    else:
        ui.show_warning("設定により検証をスキップしました（フォーマットは実行しません）。")
        logger.warning("verify=false のためフォーマットをスキップします。")
        return 0

    # --- フォーマット（検証成功時のみ、かつ実SDカード使用時のみ） ---
    if dev_source is not None:
        ui.show_info("[開発モード] フォーマットはスキップされます。")
        logger.info("開発モードのためフォーマットをスキップ")
        return 0

    if not is_root():
        ui.show_warning(
            "フォーマットには root 権限が必要です。コピーと検証は完了しましたが、"
            "フォーマットはスキップされました。sudo で再実行してください。"
        )
        logger.warning("root権限がないためフォーマットをスキップ")
        return 0

    assert device_path is not None and parent_device_path is not None and mount_point is not None
    _unmount(device_path, mount_point, logger)

    format_result = formatter.format(parent_device_path, config.filesystem)
    if not format_result.success:
        ui.show_error(format_result.error_message)
        return 1

    ui.show_completed()
    if config.beep:
        ui.beep()

    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="sdhdd",
        description="SDカードを自動でHDDへバックアップし、検証後にフォーマットするツール",
    )
    parser.add_argument(
        "-c", "--config", dest="config_path", default=None,
        help="設定ファイル(config.yaml)のパスを指定",
    )
    parser.add_argument(
        "--loop", action="store_true",
        help="1回終了せず、次のSDカード挿入を継続して待ち受ける",
    )
    parser.add_argument(
        "--dev-source", dest="dev_source", default=None, metavar="PATH",
        help=(
            "開発・動作確認用: SDカード検出をスキップし、指定フォルダをソースとして"
            "コピー/検証処理のみ実行する（フォーマットは行わない）。"
            "実機のSDカードやUSBパススルーが無い環境（WSL等）でのロジック確認に使用。"
        ),
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    _install_signal_handler()

    try:
        config = load_config(args.config_path)
    except ConfigError as exc:
        ui.show_error(str(exc))
        return 1

    logger = setup_logger(config.log_directory_path)
    dev_source = Path(args.dev_source).expanduser() if args.dev_source else None

    try:
        while True:
            exit_code = run(config, logger, dev_source=dev_source)
            if not args.loop:
                return exit_code
            ui.show_info("次のSDカードを待っています... (Ctrl+Cで終了)")
    except GracefulExit:
        ui.show_warning("\n中断されました。安全に終了します。")
        logger.warning("ユーザーによる中断 (Ctrl+C)")
        return EXIT_SAFE
    except RuntimeError as exc:
        ui.show_error(str(exc))
        logger.error("実行時エラー: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001 - 想定外のエラーも安全に捕捉する
        ui.show_error(f"予期しないエラーが発生しました: {exc}")
        logger.exception("予期しないエラー")
        return 1


if __name__ == "__main__":
    sys.exit(main())
