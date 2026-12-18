#!/usr/bin/env bash
# Run explicitly on your machine. No sudo and no model downloads.
set -euo pipefail
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || { echo 'Install FFmpeg first (macOS Homebrew: brew install ffmpeg).'; exit 1; }
command -v ffprobe >/dev/null || { echo 'FFprobe is required.'; exit 1; }
PYTHON="${PYTHON:-python3}"
"$PYTHON" -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ required"'
"$PYTHON" -m venv .venv
.venv/bin/python -m pip install Pillow python-docx python-pptx pymupdf
mkdir -p private models
chmod 700 private models
.venv/bin/python pilot.py doctor
printf '\nRun: source .venv/bin/activate\n      python pilot.py demo -o work/demo-001\n'
