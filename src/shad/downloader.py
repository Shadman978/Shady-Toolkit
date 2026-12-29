"""Site-aware downloads using installed command-line media tools."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum
from email.message import Message
from pathlib import Path
from urllib.error import URLError
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

import questionary
from questionary import Choice
from rich.progress import BarColumn, DownloadColumn, Progress, SpinnerColumn, TextColumn, TimeRemainingColumn
from rich.table import Table

from shad.ui import STYLE, console
from shad.settings import download_root, load_settings, record_download


class DownloadMode(str, Enum):
    AUTO = "auto"
    AUDIO = "audio"
    VIDEO = "video"
    BEST = "best"


@dataclass(frozen=True)
class Site:
    name: str
    folder: str
    youtube: bool = False
    recognized: bool = True


@dataclass(frozen=True)
class FormatChoice:
    label: str
    format_id: str | None
    audio_only: bool = False
    has_audio: bool = False


KNOWN_SITES: dict[str, Site] = {
    "youtube.com": Site("YouTube", "YouTube", youtube=True),
    "youtu.be": Site("YouTube", "YouTube", youtube=True),
    "youtube-nocookie.com": Site("YouTube", "YouTube", youtube=True),
    "instagram.com": Site("Instagram", "Instagram"),
    "tiktok.com": Site("TikTok", "TikTok"),
    "x.com": Site("X", "X"),
    "twitter.com": Site("X", "X"),
    "reddit.com": Site("Reddit", "Reddit"),
    "redd.it": Site("Reddit", "Reddit"),
    "facebook.com": Site("Facebook", "Facebook"),
    "fb.watch": Site("Facebook", "Facebook"),
    "pinterest.com": Site("Pinterest", "Pinterest"),
    "threads.net": Site("Threads", "Threads"),
    "bsky.app": Site("Bluesky", "Bluesky"),
    "linkedin.com": Site("LinkedIn", "LinkedIn"),
    "vimeo.com": Site("Vimeo", "Vimeo"),
    "twitch.tv": Site("Twitch", "Twitch"),
}
DRM_DOMAINS = ("netflix.com", "primevideo.com", "music.apple.com", "tv.apple.com")
DIRECT_FILE_EXTENSIONS = {
    ".7z", ".apk", ".bz2", ".csv", ".dmg", ".epub", ".flac", ".gif", ".gz",
    ".jpeg", ".jpg", ".json", ".m4a", ".mkv", ".mov", ".mp3", ".mp4", ".pdf",
    ".pkg", ".png", ".rar", ".tar", ".tgz", ".txt", ".wav", ".webm", ".webp",
    ".xz", ".zip",
}


def _site_for(url: str) -> Site:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    for domain, site in KNOWN_SITES.items():
        if host == domain or host.endswith(f".{domain}"):
            return site
    name = host.split(".")[0].replace("-", " ").title() if host else "Other site"
    folder = re.sub(r"[^A-Za-z0-9._ -]+", "", name).strip() or "Other"
    return Site(name, folder, recognized=False)


def _host_matches(url: str, domains: tuple[str, ...]) -> bool:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    return any(host == domain or host.endswith(f".{domain}") for domain in domains)


def _valid_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _clipboard_urls() -> list[str]:
    if sys.platform != "darwin" or not shutil.which("pbpaste"):
        return []
    try:
        result = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=3, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [part.strip() for part in result.stdout.split() if _valid_url(part.strip())]


def _gather_urls(urls: list[str], *, interactive: bool) -> list[str]:
    found = [value.strip() for value in urls if _valid_url(value.strip())]
    if found:
        return found

    if interactive:
        clipboard = _clipboard_urls()
        if clipboard:
            answer = questionary.confirm(
                f"Use {len(clipboard)} link(s) from the clipboard?", default=True, style=STYLE
            ).ask()
            if answer:
                return clipboard
        value = questionary.text("Paste a link:", qmark="↳", style=STYLE).ask()
        if value:
            return [part.strip() for part in value.split() if _valid_url(part.strip())]
    return []


def _human_size(byte_count: int | float | None) -> str:
    if not byte_count or byte_count <= 0:
        return "size unknown"
    size = float(byte_count)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return "size unknown"


def _format_size(item: dict) -> str:
    return _human_size(item.get("filesize") or item.get("filesize_approx"))


def _get_youtube_formats(url: str, playlist: bool) -> list[dict] | None:
    executable = shutil.which("yt-dlp")
    if not executable:
        return None
    command = [executable, "--dump-single-json", "--no-warnings"]
    command.append("--yes-playlist" if playlist else "--no-playlist")
    command.append(url)
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=90, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return None
    if data.get("entries"):
        first = next((entry for entry in data["entries"] if entry), None)
        data = first or data
    return data.get("formats") or []


def _unique_formats(formats: list[dict], *, audio_only: bool) -> list[FormatChoice]:
    best_by_quality: dict[tuple, dict] = {}
    for item in formats:
        vcodec = item.get("vcodec")
        acodec = item.get("acodec")
        is_audio = vcodec == "none" and acodec not in (None, "none")
        if audio_only:
            if not is_audio:
                continue
            quality = round(float(item.get("abr") or item.get("tbr") or 0) / 16) * 16
            key = (quality, item.get("ext"))
            rank = (quality, item.get("filesize") or item.get("filesize_approx") or 0)
        else:
            height = item.get("height")
            if not height or vcodec in (None, "none"):
                continue
            key = (height, item.get("ext"))
            rank = (item.get("tbr") or 0, item.get("filesize") or item.get("filesize_approx") or 0)
        prior = best_by_quality.get(key)
        prior_rank = (
            (prior.get("abr") or prior.get("tbr") or 0, prior.get("filesize") or prior.get("filesize_approx") or 0)
            if audio_only and prior
            else ((prior.get("tbr") or 0, prior.get("filesize") or prior.get("filesize_approx") or 0) if prior else None)
        )
        if prior is None or rank > prior_rank:
            best_by_quality[key] = item

    ordered = sorted(
        best_by_quality.values(),
        key=lambda item: (item.get("abr") or item.get("height") or item.get("tbr") or 0),
        reverse=True,
    )[:8]
    choices: list[FormatChoice] = []
    for item in ordered:
        if audio_only:
            bitrate = round(float(item.get("abr") or item.get("tbr") or 0))
            quality = f"{bitrate} kbps" if bitrate else "Best audio"
            ext = str(item.get("ext") or "audio").upper()
            label = f"{quality} · {ext} · {_format_size(item)}"
            choices.append(FormatChoice(label, str(item.get("format_id")), audio_only=True))
        else:
            height = item.get("height")
            fps = item.get("fps")
            ext = str(item.get("ext") or "video").upper()
            label = f"{height}p" + (f" {fps:g} fps" if isinstance(fps, (int, float)) else "")
            label += f" · {ext} · {_format_size(item)}"
            choices.append(
                FormatChoice(
                    label,
                    str(item.get("format_id")),
                    has_audio=item.get("acodec") not in (None, "none"),
                )
            )
    return choices


def _pick_youtube_mode() -> DownloadMode:
    answer = questionary.select(
        "YouTube link detected. What would you like?",
        choices=[
            Choice("Video · choose a resolution", value=DownloadMode.VIDEO),
            Choice("Audio · choose a quality", value=DownloadMode.AUDIO),
            Choice("Best available video · no more questions", value=DownloadMode.BEST),
        ],
        style=STYLE,
        qmark="⬡",
    ).ask()
    return answer or DownloadMode.BEST


def _pick_youtube_format(url: str, mode: DownloadMode, playlist: bool) -> FormatChoice | None:
    formats = _get_youtube_formats(url, playlist)
    if not formats:
        console.print("[yellow]Could not list formats. SHAD will use the best available quality.[/]")
        return None
    choices = _unique_formats(formats, audio_only=mode == DownloadMode.AUDIO)
    if not choices:
        console.print("[yellow]No individual formats were returned. SHAD will use the best available quality.[/]")
        return None

    table = Table(title="Available formats", show_header=True, header_style="bold #c4b5fd")
    table.add_column("Quality", style="white")
    for choice in choices:
        table.add_row(choice.label)
    console.print(table)
    selected = questionary.select(
        "Choose a quality (best available is recommended):",
        choices=[Choice("Best available", value=None), *[Choice(item.label, value=item) for item in choices]],
        style=STYLE,
        qmark="⬡",
    ).ask()
    return selected


def _download_dir(site: Site) -> Path:
    path = download_root() / site.folder
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe_filename(value: str) -> str:
    name = Path(unquote(value)).name.strip().strip(".")
    name = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "_", name)
    return name or "download"


def _direct_file_name(url: str, site: Site) -> str | None:
    """Return a filename for an obvious direct file URL, if this is one."""
    path_name = unquote(Path(urlparse(url).path).name)
    if path_name and Path(path_name).suffix.lower() in DIRECT_FILE_EXTENSIONS:
        return _safe_filename(path_name)

    # Known media platforms are handled by yt-dlp/gallery-dl. Only probe an
    # unfamiliar host so normal site pages are not mistaken for file links.
    if site.recognized:
        return None
    try:
        request = Request(url, method="HEAD", headers={"User-Agent": "SHAD/0.1"})
        with urlopen(request, timeout=8) as response:
            disposition = response.headers.get("Content-Disposition", "")
            message = Message()
            message["content-disposition"] = disposition
            candidate = message.get_filename()
            content_type = response.headers.get_content_type().lower()
            if candidate:
                return _safe_filename(candidate)
            if content_type.startswith(("audio/", "image/", "video/")) or content_type in {
                "application/octet-stream",
                "application/pdf",
                "application/zip",
                "application/x-7z-compressed",
                "application/x-tar",
            }:
                redirected_name = unquote(Path(urlparse(response.geturl()).path).name)
                return _safe_filename(redirected_name) if redirected_name else "download"
    except (OSError, URLError, TimeoutError, ValueError):
        return None
    return None


def _download_direct_file(url: str, destination: Path, filename: str) -> int:
    aria2 = shutil.which("aria2c")
    if aria2:
        console.print("[dim]Using aria2 for parallel transfer and resume support.[/]")
        command = [
            aria2,
            "--continue=true",
            "--max-connection-per-server=8",
            "--split=8",
            "--min-split-size=1M",
            "--dir",
            str(destination),
            "--out",
            filename,
            url,
        ]
        try:
            result = subprocess.run(command, check=False)
        except OSError as exc:
            console.print(f"[red]Could not start aria2:[/] {exc}")
            return 1
        if result.returncode == 0:
            console.print("[green]Download complete.[/]")
        return result.returncode

    target = destination / filename
    temporary = target.with_name(f"{target.name}.part")
    console.print("[dim]aria2c is not installed; using SHAD's single-connection downloader.[/]")
    try:
        request = Request(url, headers={"User-Agent": "SHAD/0.1"})
        with urlopen(request, timeout=30) as response, temporary.open("wb") as output:
            length = response.headers.get("Content-Length")
            total = int(length) if length and length.isdigit() else None
            with Progress(
                SpinnerColumn(),
                TextColumn("{task.description}"),
                BarColumn(),
                DownloadColumn(),
                TimeRemainingColumn(),
                console=console,
            ) as progress:
                task = progress.add_task(filename, total=total)
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
                    progress.update(task, advance=len(chunk))
        temporary.replace(target)
        console.print("[green]Download complete.[/]")
        return 0
    except (OSError, URLError, TimeoutError, ValueError) as exc:
        console.print(f"[red]File download failed:[/] {exc}")
        console.print(f"[dim]Partial data, if any, is at {temporary}.[/]")
        return 1


def _tool_path(name: str) -> str | None:
    return shutil.which(name)


def _yt_dlp_command(
    executable: str,
    url: str,
    destination: Path,
    mode: DownloadMode,
    playlist: bool,
    selected: FormatChoice | None,
) -> list[str]:
    command = [executable, "--progress", "--paths", str(destination)]
    command += ["--output", "%(title).200B [%(id)s].%(ext)s"]
    command.append("--yes-playlist" if playlist else "--no-playlist")
    actual_mode = mode
    if actual_mode == DownloadMode.AUTO:
        actual_mode = DownloadMode.BEST

    if selected and selected.format_id:
        if selected.audio_only:
            command += ["--format", selected.format_id]
        elif selected.has_audio:
            command += ["--format", selected.format_id]
        else:
            command += ["--format", f"{selected.format_id}+bestaudio/best"]
    elif actual_mode == DownloadMode.AUDIO:
        command += ["--extract-audio", "--audio-format", str(load_settings()["audio_format"])]
    elif actual_mode in {DownloadMode.VIDEO, DownloadMode.BEST}:
        command += ["--format", "bestvideo+bestaudio/best"]
    command.append(url)
    return command


def _run_download(url: str, mode: DownloadMode, playlist: bool, interactive: bool) -> int:
    site = _site_for(url)
    if _host_matches(url, DRM_DOMAINS):
        console.print("[red]SHAD cannot download from this DRM-protected service.[/]")
        return 1
    if _host_matches(url, ("spotify.com",)):
        console.print("[yellow]Spotify links are not supported by SHAD. Use Spotify's own offline feature for authorized listening.[/]")
        return 1
    destination = _download_dir(site)
    console.print(f"\n[bold #c4b5fd]{site.name}[/] [dim]→[/] {destination}")

    direct_file = _direct_file_name(url, site)
    if direct_file:
        return _download_direct_file(url, destination, direct_file)

    selected: FormatChoice | None = None
    effective_mode = mode
    if site.youtube and interactive and mode == DownloadMode.AUTO:
        preferred = load_settings()["youtube_default"]
        preferred_modes = {
            "video": DownloadMode.VIDEO,
            "audio": DownloadMode.AUDIO,
            "best": DownloadMode.BEST,
        }
        effective_mode = preferred_modes[preferred] if preferred in preferred_modes else _pick_youtube_mode()
    if site.youtube and interactive and effective_mode in {DownloadMode.AUDIO, DownloadMode.VIDEO}:
        selected = _pick_youtube_format(url, effective_mode, playlist)

    ytdlp = _tool_path("yt-dlp")
    gallery = _tool_path("gallery-dl")
    if ytdlp:
        command = _yt_dlp_command(ytdlp, url, destination, effective_mode, playlist, selected)
        try:
            result = subprocess.run(command, check=False)
        except OSError as exc:
            console.print(f"[red]Could not start yt-dlp:[/] {exc}")
            result = None
        if result and result.returncode == 0:
            console.print("[green]Download complete.[/]")
            return 0
        if effective_mode in {DownloadMode.AUDIO, DownloadMode.VIDEO} and site.youtube:
            console.print("[red]The selected YouTube download failed.[/]")
            return result.returncode if result else 1
        console.print("[yellow]yt-dlp could not handle this link. Trying gallery-dl if installed…[/]")
    else:
        console.print("[yellow]yt-dlp is not installed.[/]")

    if gallery and effective_mode not in {DownloadMode.AUDIO, DownloadMode.VIDEO}:
        try:
            result = subprocess.run([gallery, "--dest", str(destination), url], check=False)
        except OSError as exc:
            console.print(f"[red]Could not start gallery-dl:[/] {exc}")
            return 1
        if result.returncode == 0:
            console.print("[green]Download complete.[/]")
            return 0
        return result.returncode

    if not gallery:
        console.print("[dim]gallery-dl is optional and was not found.[/]")
    console.print("[red]No downloader handled this link. Check the URL and installed tools.[/]")
    return 1


def download_urls(
    urls: list[str],
    *,
    mode: DownloadMode = DownloadMode.AUTO,
    playlist: bool = False,
    interactive: bool = False,
) -> int:
    resolved = _gather_urls(urls, interactive=interactive)
    if not resolved:
        console.print("[red]No valid http(s) link provided.[/]")
        return 2

    if len(resolved) > 1 and interactive:
        console.print(f"[bold]Queue ready:[/] {len(resolved)} links, processed in order.")
        if not questionary.confirm("Start this download queue?", default=True, style=STYLE).ask():
            return 1

    status = 0
    for url in resolved:
        if not _valid_url(url):
            console.print(f"[red]Skipping invalid link:[/] {url}")
            status = 2
            continue
        site = _site_for(url)
        current = _run_download(url, mode, playlist, interactive)
        record_download(
            url,
            site.name,
            "complete" if current == 0 else "failed",
            mode.value,
            str(_download_dir(site)),
            playlist=playlist,
        )
        if current != 0:
            status = current
    return status
