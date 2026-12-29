"""Command-line entry point and top-level SHAD dashboard."""

from __future__ import annotations

import argparse
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path

import questionary
from questionary import Choice
from rich.table import Table

from shad.downloader import DownloadMode, download_urls
from shad.settings import failed_history, load_settings, read_history, save_settings
from shad.ui import STYLE, console, show_header


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shad",
        description="A personal command-line toolkit for macOS.",
    )
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("help", help="show available SHAD commands")
    subparsers.add_parser("doctor", help="check SHAD and downloader dependencies")
    history = subparsers.add_parser("history", help="show recent downloads")
    history.add_argument("--limit", type=int, default=20)
    history.add_argument("--retry-failed", action="store_true")
    subparsers.add_parser("config", help="edit SHAD download preferences")
    download = subparsers.add_parser(
        "download",
        help="download media from one or more links",
        description="Detect a link's site and start the appropriate download flow.",
    )
    download.add_argument(
        "urls",
        nargs="*",
        metavar="URL",
        help="one or more links (leave blank to open the download menu)",
    )
    modes = download.add_mutually_exclusive_group()
    modes.add_argument("-a", "--audio", action="store_true", help="download audio")
    modes.add_argument("-v", "--video", action="store_true", help="download video")
    modes.add_argument(
        "-b", "--best", action="store_true", help="skip prompts and choose the best available quality"
    )
    download.add_argument(
        "-p", "--playlist", action="store_true", help="download the full playlist when the link is one"
    )
    return parser


def _menu_download() -> None:
    while True:
        choice = questionary.select(
            "Download",
            choices=[
                Choice("Paste a link and detect the site", value="paste"),
                Choice("Use the last copied link", value="clipboard"),
                Choice("Back to SHAD", value="back"),
            ],
            style=STYLE,
            qmark="⬡",
        ).ask()
        if choice in (None, "back"):
            return

        if choice == "clipboard":
            download_urls([], interactive=True)
            continue

        raw = questionary.text(
            "Paste a URL (or several URLs separated by spaces):",
            style=STYLE,
            qmark="↳",
        ).ask()
        if raw is None:
            continue
        urls = raw.split()
        download_urls(urls, interactive=True)


def run_dashboard() -> int:
    while True:
        show_header()
        choice = questionary.select(
            "What would you like to do?",
            choices=[
                Choice("Download", value="download"),
                Choice("Download history", value="history"),
                Choice("Preferences", value="config"),
                Choice("Dependency check", value="doctor"),
                Choice("Exit", value="exit"),
            ],
            style=STYLE,
            qmark="⬡",
        ).ask()

        if choice in (None, "exit"):
            console.print("[dim]SHAD closed.[/]")
            return 0
        if choice == "download":
            _menu_download()
            continue
        if choice == "history":
            show_history(20)
            continue
        if choice == "config":
            configure()
            continue
        if choice == "doctor":
            doctor()
            continue

        console.print(f"\n[dim]{choice.title()} tools are planned for a later module.[/]\n")
        questionary.press_any_key_to_continue("Back to the dashboard", style=STYLE).ask()


def main(argv: Sequence[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)

    try:
        if args.command is None:
            return run_dashboard()

        if args.command == "help":
            parser.print_help()
            return 0

        if args.command == "doctor":
            return doctor()
        if args.command == "history":
            if args.retry_failed:
                failed = failed_history()
                if not failed:
                    console.print("[green]No failed downloads to retry.[/]")
                    return 0
                if sys.stdin.isatty() and not questionary.confirm(
                    f"Retry {len(failed)} failed download(s)?", default=True, style=STYLE
                ).ask():
                    return 1
                result = 0
                for row in failed:
                    try:
                        previous_mode = DownloadMode(row.get("mode", "auto"))
                    except ValueError:
                        previous_mode = DownloadMode.AUTO
                    current = download_urls(
                        [row["url"]],
                        mode=previous_mode,
                        playlist=bool(row.get("playlist", False)),
                        interactive=sys.stdin.isatty(),
                    )
                    if current != 0:
                        result = current
                return result
            show_history(args.limit)
            return 0
        if args.command == "config":
            return configure()

        if args.command == "download":
            if args.audio:
                mode = DownloadMode.AUDIO
            elif args.video:
                mode = DownloadMode.VIDEO
            elif args.best:
                mode = DownloadMode.BEST
            else:
                mode = DownloadMode.AUTO
            return download_urls(
                args.urls,
                mode=mode,
                playlist=args.playlist,
                interactive=sys.stdin.isatty(),
            )

        parser.print_help()
        return 0
    except KeyboardInterrupt:
        console.print("\n[dim]Cancelled.[/]")
        return 130


def doctor() -> int:
    table = Table(title="SHAD system check", header_style="bold #c4b5fd")
    table.add_column("Component")
    table.add_column("Status")
    table.add_column("Details")
    python_ok = sys.version_info >= (3, 11)
    table.add_row("Python", "[green]ready[/]" if python_ok else "[red]too old[/]", sys.version.split()[0])
    missing = not python_ok
    for name, executable, required in [("yt-dlp", "yt-dlp", True), ("ffmpeg", "ffmpeg", True), ("aria2", "aria2c", True), ("gallery-dl", "gallery-dl", False)]:
        path = shutil.which(executable)
        table.add_row(name, "[green]ready[/]" if path else ("[yellow]missing[/]" if required else "[dim]optional[/]"), path or "not found")
        missing = missing or (required and not path)
    console.print(table)
    if missing:
        console.print("Install required tools with: [bold]brew install yt-dlp ffmpeg aria2[/]")
        return 1
    return 0


def show_history(limit: int) -> None:
    rows = read_history(max(1, limit))
    if not rows:
        console.print("[dim]No downloads recorded yet.[/]")
        return
    table = Table(title="Recent downloads", header_style="bold #c4b5fd")
    for column in ("When", "Site", "Result", "Link", "Folder"):
        table.add_column(column)
    for row in rows:
        table.add_row(row.get("time", ""), row.get("site", ""), row.get("status", ""), row.get("url", ""), row.get("destination", ""))
    console.print(table)


def configure() -> int:
    values = load_settings()
    folder = questionary.text("Download folder:", default=str(values["download_dir"]), style=STYLE).ask()
    if folder is None:
        return 1
    audio = questionary.select("Default audio format:", choices=["best", "mp3", "m4a", "flac", "wav"], default=values["audio_format"], style=STYLE).ask()
    if audio is None:
        return 1
    youtube = questionary.select("YouTube default:", choices=["ask", "video", "audio", "best"], default=values["youtube_default"], style=STYLE).ask()
    if youtube is None:
        return 1
    values.update(download_dir=str(Path(folder).expanduser()), audio_format=audio, youtube_default=youtube)
    save_settings(values)
    console.print("[green]Preferences saved.[/]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
