"""Local HTML and narrated video renderers; model-specific backends can be added."""
from __future__ import annotations

import html
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from .core import save_json, validate


def render_html(pir: dict, out: Path) -> None:
    validate(pir)
    esc = html.escape
    sections = []
    for i, s in enumerate(pir["segments"], 1):
        refs = ", ".join(s["sources"])
        sections.append(f'''<section id="{esc(s['id'])}"><p class="kicker">DOC2VIDEO / {i:02d}</p>
<h2>{esc(s['slide']['title'])}</h2><p class="body">{esc(s['slide']['body'])}</p>
<details><summary>Narration and provenance</summary><p>{esc(s['narration'])}</p>
<small>{esc(refs)}</small></details></section>''')
    result = f'''<!doctype html><html lang="{esc(pir['target']['language'])}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(pir['title'])}</title>
<style>body{{margin:0;background:#071728;color:#f5f8ff;font:18px system-ui,sans-serif}}main{{max-width:1000px;margin:auto;padding:28px}}section{{box-sizing:border-box;background:#102a42;border:1px solid #2d5069;border-radius:18px;min-height:440px;margin:24px 0;padding:48px;display:flex;flex-direction:column;justify-content:center}}.kicker{{font-size:14px;letter-spacing:.16em;color:#73e5cf}}h1{{font-size:2rem}}h2{{font-size:clamp(24px,4vw,46px);margin:4px 0 24px;overflow-wrap:anywhere}}.body{{font-size:clamp(18px,2.8vw,29px);line-height:1.55;overflow-wrap:anywhere}}details{{color:#bed2e5;font-size:16px;margin-top:24px}}footer{{color:#bed2e5}}@media(max-width:600px){{main{{padding:12px}}section{{padding:24px}}}}</style>
<main><h1>{esc(pir['title'])}</h1><p>Generated presentation · {len(sections)} segments</p>{''.join(sections)}<footer>Source: {esc(pir['source']['filename'])} · SHA-256: {esc(pir['source']['sha256'])}</footer></main></html>'''
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(result, encoding="utf-8")


def run(args, cwd=None):
    return subprocess.run(args, cwd=cwd, check=True, text=True, capture_output=True).stdout


def render_video(pir: dict, out: Path, audio_dir: Path | None = None, avatar_dir: Path | None = None) -> dict:
    """Render slides with measured speech timing, optionally from supplied WAVs."""
    validate(pir)
    if pir["target"]["avatar"] is not None:
        raise ValueError("Avatar renderer not implemented; use target.avatar=null")
    if audio_dir is None and (pir["target"]["language"] != "en" or pir["target"]["voice"] != "baseline"):
        raise ValueError("Built-in narration is English baseline only; supply per-segment WAV files")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise ValueError("FFmpeg and FFprobe are required")
    if audio_dir is None and "flite" not in run(["ffmpeg", "-hide_banner", "-filters"]):
        raise ValueError("FFmpeg lacks libflite. Supply WAV files with --audio-dir")
    from PIL import Image, ImageDraw, ImageFont

    def font(size, bold=False):
        candidates = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf", "Arial.ttf"]
        for name in candidates:
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        raise ValueError("Install DejaVu Sans or Arial for video rendering")

    def fit(draw, text, width, max_height, size, minimum, bold=False):
        for n in range(size, minimum-1, -1):
            f = font(n, bold)
            # Wrap on words; split unbreakably long tokens.
            lines, line = [], ""
            for word in text.split():
                while draw.textlength(word, font=f) > width:
                    k = max(1, len(word)//2)
                    while k > 1 and draw.textlength(word[:k], font=f) > width:
                        k //= 2
                    if line:
                        lines.append(line); line = ""
                    lines.append(word[:k]); word = word[k:]
                candidate = (line + " " + word).strip()
                if line and draw.textlength(candidate, font=f) > width:
                    lines.append(line); line = word
                else:
                    line = candidate
            if line:
                lines.append(line)
            spacing = int(n*0.28)
            joined = "\n".join(lines)
            bbox = draw.multiline_textbbox((0,0), joined, font=f, spacing=spacing)
            if bbox[3] - bbox[1] <= max_height:
                return joined, f, spacing
        raise ValueError("Slide text is too long; split it into more segments")

    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    audio_dir = audio_dir.resolve() if audio_dir else None
    avatar_dir = avatar_dir.resolve() if avatar_dir else None
    if avatar_dir and not audio_dir:
        raise ValueError("Avatar composition requires original scene WAVs")
    timeline = {"engine": "external-wav" if audio_dir else "ffmpeg-flite", "avatar_overlay": bool(avatar_dir), "segments": []}
    elapsed = 0.0
    with tempfile.TemporaryDirectory(prefix="doc2video-") as tmp:
        work = Path(tmp)
        for i, seg in enumerate(pir["segments"], 1):
            stem = f"scene{i:04d}"
            image = Image.new("RGB", (1280, 720), "#081b2e")
            d = ImageDraw.Draw(image)
            d.rectangle((0,0,1280,12), fill="#5de0c3")
            d.text((72,55), f"DOC2VIDEO / {i:02d}", fill="#5de0c3", font=font(24, True))
            d.line((72,106,1208,106), fill="#31556d", width=2)
            title, tf, ts = fit(d, seg["slide"]["title"], (730 if avatar_dir else 1136), 182, 52 if avatar_dir else 60, 30, True)
            d.multiline_text((72,130), title, fill="#f5f8ff", font=tf, spacing=ts)
            body, bf, bs = fit(d, seg["slide"]["body"], (730 if avatar_dir else 1136), 285, 32 if avatar_dir else 40, 23)
            d.multiline_text((72,335), body, fill="#c9deeb", font=bf, spacing=bs)
            d.text((72,655), "SYNTHETIC AVATAR / GENERATED PRESENTATION" if avatar_dir else "SYNTHETIC NARRATION / GENERATED PRESENTATION", fill="#5de0c3", font=font(18))
            d.text((1208,655), f"{i} / {len(pir['segments'])}", fill="#c9deeb", font=font(18), anchor="ra")
            image.save(work / f"{stem}.png")
            wav = work / f"{stem}.wav"
            if audio_dir:
                # Segment IDs need not be safe filenames; reject traversals.
                sid = seg["id"]
                if Path(sid).name != sid or sid in {".", ".."}:
                    raise ValueError("Invalid segment ID for audio lookup")
                incoming = audio_dir / f"{sid}.wav"
                if not incoming.is_file():
                    raise ValueError(f"Missing audio: {incoming.name}")
                run(["ffmpeg", "-y", "-i", str(incoming), "-ar", "24000", "-ac", "1", str(wav)])
            else:
                (work / f"{stem}.txt").write_text(seg["narration"], encoding="utf-8")
                run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"flite=textfile={stem}.txt:voice=slt", "-ar", "24000", "-ac", "1", wav.name], cwd=work)
            duration = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(wav)]).strip())
            if duration <= 0:
                raise ValueError("Empty speech audio")
            duration = max(1.0, duration + 0.35)
            cmd=["ffmpeg", "-y", "-loop", "1", "-framerate", "25", "-i", str(work / f"{stem}.png"), "-i", str(wav)]
            if avatar_dir:
                avatar=avatar_dir/f"{seg['id']}.mp4"
                if not avatar.is_file(): raise ValueError(f"Missing avatar clip: {avatar.name}")
                vdur=float(run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=duration","-of","default=nw=1:nk=1",str(avatar)]).strip())
                if abs(vdur-(duration-0.35)) > 0.75: raise ValueError(f"Avatar duration mismatch: {avatar.name}")
                cmd += ["-i",str(avatar),"-filter_complex","[2:v]scale=370:420:force_original_aspect_ratio=decrease,pad=370:420:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,tpad=stop_mode=clone:stop_duration=1[face];[0:v][face]overlay=838:160[v]","-map","[v]","-map","1:a:0"]
            cmd += ["-af", "apad", "-t", str(duration), "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "24000", "-ac", "1", str(work / f"{stem}.mp4")]
            run(cmd)
            actual = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(work / f"{stem}.mp4")]).strip())
            timeline["segments"].append({"id": seg["id"], "start_seconds": round(elapsed, 3), "duration_seconds": round(actual, 3)})
            elapsed += actual
        (work / "concat.txt").write_text("".join(f"file 'scene{i:04d}.mp4'\n" for i in range(1,len(pir["segments"])+1)), encoding="utf-8")
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "1", "-i", str(work / "concat.txt"), "-c", "copy", "-movflags", "+faststart", str(out)])
    timeline["duration_seconds"] = round(elapsed, 3)
    save_json(out.with_suffix(".timeline.json"), timeline)
    return timeline
