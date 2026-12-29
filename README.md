# SHAD

SHAD is a personal command-line toolkit for macOS. It starts with one clear command surface: run `shad` for the keyboard-driven dashboard, or use a direct command such as `shad download <link>`.

![SHAD terminal dashboard](assets/shad-dashboard.png)

The project is open source and designed for personal use first. New modules can grow behind the same top-level command without putting the application in shell startup files.

## Inspiration

SHAD's link-first download flow was inspired by [Kagewerk Download](https://github.com/aryanmaurya397/kagewerk-download) by [@aryanmaurya397](https://github.com/aryanmaurya397). SHAD is an independent implementation.

## Current features

- `shad` opens the main terminal menu.
- `shad doctor` checks Python and the downloader tools, with install guidance for missing requirements.
- `shad config` saves your download folder, audio format, and default YouTube flow.
- `shad download <link>` detects the site from the URL and starts the download.
- Multiple links can be passed to `shad download` to build a sequential queue; interactive queues ask before starting.
- `shad history` shows recent results, and `shad history --retry-failed` retries failed entries.
- YouTube and YouTube Music offer a video or audio choice, then list available quality options and approximate sizes.
- Direct file links use `aria2` for parallel transfers and resume support when it is installed; otherwise SHAD streams the file with a progress bar.
- Other links go through `yt-dlp`; if that cannot handle the link, SHAD tries `gallery-dl` when it is installed.
- Downloads are grouped in `~/Downloads/SHAD/<site>/`.
- With `shad download` and no URL, SHAD opens its download menu. It can use a valid URL from the macOS clipboard or ask you to paste one.

### Site behavior

| Site or link | SHAD behavior |
| --- | --- |
| YouTube and YouTube Music | Interactive video/audio choice and available quality list; `--best` skips the picker. |
| Instagram, LinkedIn, Threads, X, Reddit, Facebook, TikTok, Pinterest, Bluesky, Vimeo, Twitch | No site-specific questions; asks `yt-dlp` for its best available media, then tries `gallery-dl` if needed. Actual support depends on the site and installed tool versions. |
| Direct file links | Uses `aria2` for parallel transfer and resume when installed. |
| Other sites | Tries `yt-dlp`, then `gallery-dl`. |
| Spotify | Not supported. SHAD does not retrieve Spotify tracks through another service. |
| Netflix, Prime Video, Apple TV, Apple Music | Rejected with a DRM-protected service message. |

## Requirements

- macOS with Python 3.11 or newer
- `yt-dlp` for video and audio downloads
- `ffmpeg` for media merging and audio conversion
- `aria2` for parallel file downloads and resuming partial transfers
- `gallery-dl` is optional and provides a second handler for supported gallery links

Install command-line tools with Homebrew if needed:

```sh
brew install yt-dlp ffmpeg aria2 gallery-dl
```

## Install SHAD for development

From this project directory, create an isolated environment and install the command:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

For a system-wide install on macOS, run the installer from the repository. It installs SHAD under the detected Homebrew prefix (or `/usr/local`) and adds `shad` to that prefix's `bin` directory:

```sh
./install.sh
```

Then use:

```sh
shad
shad download 'https://example.com/media-link'
shad download --audio 'https://www.youtube.com/watch?v=VIDEO_ID'
shad download --best 'https://www.youtube.com/watch?v=VIDEO_ID'
shad download --playlist 'https://www.youtube.com/playlist?list=PLAYLIST_ID'
```

Quote URLs in the shell. Characters like `&` have special meaning to zsh and bash when they are not quoted.

## Development notes

- Source code lives in `src/shad/` and the installed command is declared in `pyproject.toml`.
- The downloader invokes the user's installed `yt-dlp` and `gallery-dl` binaries directly; it does not install or update those tools.

## License

MIT. See [LICENSE](LICENSE).
