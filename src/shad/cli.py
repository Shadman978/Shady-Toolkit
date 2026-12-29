"""Command-line entry point and top-level SHAD dashboard."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

import questionary
from questionary import Choice

from shad.downloader import DownloadMode, download_urls
from shad.ui import STYLE, console, show_header


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shad",
        description="A personal command-line toolkit for macOS.",
    )
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("help", help="show available SHAD commands")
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
                Choice("System tools  ·  coming soon", value="system"),
                Choice("Network tools  ·  coming soon", value="network"),
                Choice("File tools  ·  coming soon", value="files"),
                Choice("Developer tools  ·  coming soon", value="developer"),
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


if __name__ == "__main__":
    sys.exit(main())
