"""rich を用いた画面表示ユーティリティ。"""

from __future__ import annotations

import sys

from rich.console import Console
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    Progress,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

console = Console()


def show_waiting() -> None:
    console.print("[bold cyan]SDカードを待っています...[/bold cyan]")


def show_detected(device: str, capacity_gb: float) -> None:
    text = f"デバイス : {device}\n容量     : {capacity_gb:.1f}GB"
    console.print(Panel(text, title="SDカード検出", border_style="green"))


def make_copy_progress() -> Progress:
    """コピー用のプログレスバーを生成する。"""
    return Progress(
        TextColumn("[bold blue]コピー中"),
        BarColumn(bar_width=None),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TextColumn("•"),
        TextColumn("{task.fields[transferred]}"),
        TextColumn("/"),
        TextColumn("{task.fields[total_str]}"),
        TextColumn("•"),
        TransferSpeedColumn(),
        TextColumn("•"),
        TimeRemainingColumn(),
        console=console,
    )


def make_verify_progress() -> Progress:
    """検証用のプログレスバーを生成する。"""
    return Progress(
        TextColumn("[bold magenta]検証中"),
        BarColumn(bar_width=None),
        TextColumn("{task.completed}/{task.total} ファイル"),
        console=console,
    )


def show_verify_failed(mismatched_files: list[str]) -> None:
    console.print(Panel.fit(
        "[bold red]検証失敗[/bold red]\n\n"
        "一致しないファイルがあります。\n\n"
        "SDカードはフォーマットされませんでした。",
        border_style="red",
    ))
    if mismatched_files:
        console.print("[red]不一致ファイル (先頭10件):[/red]")
        for f in mismatched_files[:10]:
            console.print(f"  - {f}")


def show_copy_failed(reason: str) -> None:
    console.print(Panel.fit(
        f"[bold red]コピー失敗[/bold red]\n\n{reason}\n\n"
        "SDカードはフォーマットされませんでした。",
        border_style="red",
    ))


def show_insufficient_space(required_gb: float, available_gb: float) -> None:
    console.print(Panel.fit(
        f"[bold red]保存先の容量が不足しています[/bold red]\n\n"
        f"必要容量: {required_gb:.1f}GB\n"
        f"空き容量: {available_gb:.1f}GB\n\n"
        "処理を中止しました。",
        border_style="red",
    ))


def show_completed() -> None:
    console.print(Panel.fit(
        "[bold green]コピー完了\n検証成功\nフォーマット完了[/bold green]\n\n"
        "SDカードを取り外してください。",
        border_style="green",
    ))


def beep() -> None:
    """ベル音を鳴らす。"""
    sys.stdout.write("\a")
    sys.stdout.flush()


def show_error(message: str) -> None:
    console.print(f"[bold red]エラー: {message}[/bold red]")


def show_info(message: str) -> None:
    console.print(f"[cyan]{message}[/cyan]")


def show_warning(message: str) -> None:
    console.print(f"[yellow]{message}[/yellow]")


def confirm_root_action(description: str) -> None:
    console.print(f"[yellow]この処理には root 権限が必要です: {description}[/yellow]")
