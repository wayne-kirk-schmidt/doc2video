"""Command-line interface."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from . import __version__
from .core import compile_presentation, read_source, save_json, transform, validate
from .render import render_html, render_video


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv=None):
    p = argparse.ArgumentParser(prog="doc2video", description="Compile content into a portable, transformable presentation.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="verb", required=True)
    for verb in ("decompose", "build"):
        s = sub.add_parser(verb)
        s.add_argument("source", type=Path)
        s.add_argument("-o", "--output", required=True, type=Path, help="PIR JSON path for decompose; output directory for build")
        s.add_argument("--language", default="en", help="Language of the source (not a translation request)")
        s.add_argument("--max-words", type=int, default=55)
        if verb == "build":
            s.add_argument("--video", action="store_true")
            s.add_argument("--audio-dir", type=Path)
    t = sub.add_parser("transform")
    t.add_argument("pir", type=Path)
    t.add_argument("--patch", required=True, type=Path)
    t.add_argument("-o", "--output", required=True, type=Path)
    c = sub.add_parser("compose")
    c.add_argument("pir", type=Path)
    c.add_argument("-o", "--output", required=True, type=Path)
    c.add_argument("--format", choices=["html", "mp4"], default="html")
    c.add_argument("--audio-dir", type=Path)
    v = sub.add_parser("verify")
    v.add_argument("pir", type=Path)
    v.add_argument("--source", type=Path)
    a = p.parse_args(argv)
    try:
        if a.verb in {"build", "decompose"}:
            pir = compile_presentation(a.source, a.language, a.max_words)
            validate(pir)
            if a.verb == "decompose":
                save_json(a.output, pir)
            else:
                a.output.mkdir(parents=True, exist_ok=True)
                save_json(a.output / "presentation.pir.json", pir)
                render_html(pir, a.output / "presentation.html")
                if a.video:
                    render_video(pir, a.output / "presentation.mp4", a.audio_dir)
        elif a.verb == "transform":
            save_json(a.output, transform(load(a.pir), load(a.patch)))
        elif a.verb == "compose":
            pir = load(a.pir)
            if a.format == "html":
                render_html(pir, a.output)
            else:
                render_video(pir, a.output, a.audio_dir)
        else:
            pir = load(a.pir)
            validate(pir)
            if a.source:
                if hashlib.sha256(a.source.read_bytes()).hexdigest() != pir["source"]["sha256"]:
                    raise ValueError("Source hash mismatch")
                if read_source(a.source) != pir["source"]["blocks"]:
                    raise ValueError("Extracted source blocks do not match supplied file")
            print(f"PASS: {len(pir['segments'])} segments; extracted source coverage verified")
            return 0
        print(f"Created {a.output}")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ImportError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError):
            print(exc.stderr[-2000:] if exc.stderr else "", file=sys.stderr)
        return 1
