#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-python3}"
if [[ -n "${SHAD_PREFIX:-}" ]]; then
  PREFIX="$SHAD_PREFIX"
elif command -v brew >/dev/null 2>&1; then
  PREFIX="$(brew --prefix)"
else
  PREFIX="/usr/local"
fi
INSTALL_DIR="$PREFIX/lib/shad"
COMMAND_DIR="$PREFIX/bin"

if [[ "$(uname -s)" != "Darwin" ]]; then
  printf 'SHAD currently targets macOS.\n' >&2
  exit 1
fi
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  printf 'Python 3.11 or newer is required.\n' >&2
  exit 1
fi

printf 'Installing SHAD to %s (system-wide command: %s/shad)\n' "$INSTALL_DIR" "$COMMAND_DIR"
sudo mkdir -p "$INSTALL_DIR" "$COMMAND_DIR"
sudo "$PYTHON" -m venv "$INSTALL_DIR/venv"
sudo "$INSTALL_DIR/venv/bin/python" -m pip install --upgrade "$PROJECT_DIR"
sudo ln -sf "$INSTALL_DIR/venv/bin/shad" "$COMMAND_DIR/shad"
printf 'Installed. Run: shad\n'
