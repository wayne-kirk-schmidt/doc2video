"""Render a reusable face clip with a clean audio stem and timing report."""
import argparse
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess

import mac_poc
import pilot

LANGUAGES = {"en": "english", "ja": "japanese", "de": "german", "ru": "russian",
             "es": "spanish", "fr": "french", "zh": "chinese", "ko": "korean"}
FPS = 25


def stream_info(path, kind):
    probe = pilot.probe(path)
    stream = next((s for s in probe["streams"] if s["codec_type"] == kind), None)
    if not stream:
        raise ValueError(f"Missing {kind} stream in {path}")
    try:
        duration = float(stream["duration"])
    except (KeyError, ValueError):
        duration = float(probe["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Invalid {kind} duration in {path}")
    return stream, duration


def parse_crop(text):
    try:
        crop = [int(field) for field in text.split(":")]
        if len(crop) != 4 or min(crop) < 0 or min(crop[2:]) < 2 or any(x % 2 for x in crop):
            raise ValueError
        return crop
    except ValueError as exc:
        raise argparse.ArgumentTypeError("crop must be X:Y:WIDTH:HEIGHT with even values") from exc


def export_face(avatar, audio, output, crop_report, offset_ms):
    av_stream, avatar_duration = stream_info(avatar, "video")
    _, audio_duration = stream_info(audio, "audio")
    x, y, width, height = crop_report["crop"]
    if x + width > av_stream["width"] or y + height > av_stream["height"]:
        raise ValueError(f"Crop exceeds {av_stream['width']}×{av_stream['height']} source frame")
    delta = avatar_duration - audio_duration
    if abs(delta) > 0.25:
        raise ValueError(f"MuseTalk video and voice differ by {delta:+.3f}s. Inspect the raw clip before forcing a match.")
    filters = [f"crop={width}:{height}:{x}:{y}", "setsar=1", f"fps={FPS}", "setpts=PTS-STARTPTS"]
    if offset_ms < 0:
        filters.extend([f"trim=start={-offset_ms / 1000:.6f}", "setpts=PTS-STARTPTS"])
    elif offset_ms > 0:
        filters.append(f"tpad=start_mode=clone:start_duration={offset_ms / 1000:.6f}")
    # Quantize to the next frame so the video never truncates the audio tail.
    frame_count = math.ceil(audio_duration * FPS)
    filters.extend([f"tpad=stop_mode=clone:stop={FPS}", f"setpts=N/({FPS}*TB)"])
    silent = output / "face-silent.mp4"
    video = output / "face.mp4"
    pilot.check(["ffmpeg", "-v", "error", "-i", avatar, "-an", "-vf", ",".join(filters),
                 "-r", str(FPS), "-frames:v", str(frame_count), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart", silent])
    pilot.check(["ffmpeg", "-v", "error", "-i", silent, "-i", audio, "-map", "0:v:0",
                 "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                 "-movflags", "+faststart", video])
    final_video, end_video = stream_info(video, "video")
    final_audio, end_audio = stream_info(video, "audio")
    if abs(end_video - end_audio) > 2 / FPS:
        raise ValueError(f"Exported A/V duration mismatch: video {end_video:.3f}s, audio {end_audio:.3f}s")
    return {
        **crop_report, "raw_video_seconds": avatar_duration, "voice_seconds": audio_duration,
        "raw_video_minus_audio_seconds": round(delta, 6), "video_offset_ms": offset_ms,
        "muxed_video_seconds": end_video, "muxed_audio_seconds": end_audio,
        "muxed_video_start_seconds": final_video.get("start_time"),
        "muxed_audio_start_seconds": final_audio.get("start_time"),
        "fps": float(Fraction(final_video["avg_frame_rate"])),
    }


def export_oval_alpha(silent, output):
    """Create an editable oval matte with transparency for video editors."""
    from PIL import Image, ImageDraw
    from tempfile import TemporaryDirectory

    stream, _ = stream_info(silent, "video")
    width, height = stream["width"], stream["height"]
    with TemporaryDirectory(prefix="doc2video-matte-") as directory:
        mask_path = Path(directory) / "oval.png"
        mask = Image.new("L", (width * 2, height * 2))
        ImageDraw.Draw(mask).ellipse((width * 0.12, height * 0.06, width * 1.88,
                                      height * 1.94), fill=255)
        mask.resize((width, height), Image.Resampling.LANCZOS).save(mask_path)
        pilot.check([
            "ffmpeg", "-v", "error", "-filter_complex_threads", "1", "-i", silent,
            "-loop", "1", "-framerate", str(FPS), "-i", mask_path,
            "-filter_complex", "[0:v]format=yuv444p[base];[1:v]format=gray[mask];"
            "[base][mask]alphamerge=shortest=1[out]",
            "-map", "[out]", "-an", "-c:v", "prores_ks", "-profile:v", "4",
            "-pix_fmt", "yuva444p10le", output,
        ])
    stream, _ = stream_info(output, "video")
    if not stream["pix_fmt"].startswith("yuva"):
        raise ValueError("The rendered ProRes clip has no alpha channel")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--text-file", type=Path)
    source.add_argument("--audio", type=Path)
    parser.add_argument("--language", choices=[*LANGUAGES, "da"], default="en")
    parser.add_argument("--profile", default="wayne-reference-v1")
    parser.add_argument("--data", type=Path, default=pilot.ROOT / "private")
    parser.add_argument("--model", type=Path, default=pilot.ROOT / "models/qwen-mlx-06b")
    parser.add_argument("--musetalk", type=Path, default=pilot.ROOT / "workers/musetalk-mac")
    parser.add_argument("--reference-start", type=float, default=0)
    parser.add_argument("--reference-seconds", type=float, default=3)
    parser.add_argument("--video-offset-ms", type=int, default=0)
    parser.add_argument("--alpha", action="store_true", help="also export a silent ProRes clip with an oval alpha matte")
    parser.add_argument("--crop", type=parse_crop, help="optional manual X:Y:WIDTH:HEIGHT")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    try:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", args.profile):
            raise ValueError("Invalid profile ID")
        if not 0 <= args.reference_start or not 0.2 <= args.reference_seconds <= 10:
            raise ValueError("Reference start must be nonnegative. Window must be 0.2–10 seconds.")
        if abs(args.video_offset_ms) > 500:
            raise ValueError("Offset must be within ±500 ms")
        if args.text_file and args.language == "da":
            raise ValueError("Qwen3-TTS does not list Danish. Supply a Danish recording with --audio.")
        model, checkout = args.model.resolve(), args.musetalk.resolve()
        worker = checkout / ".venv/bin/python"
        dependencies = [worker, checkout / "upstream/models/musetalkV15/unet.pth"]
        if args.text_file:
            dependencies.append(model / "config.json")
        for path in dependencies:
            if not path.is_file():
                raise ValueError(f"Missing local asset {path}")
        ref_audio, ref_text, reference = mac_poc.inputs_for_profile(
            args.data.resolve(), args.profile, require_voice=bool(args.text_file)
        )
        _, length = stream_info(reference, "video")
        if args.reference_start + args.reference_seconds > length + 0.04:
            raise ValueError("Selected reference window extends past your capture")
        text = args.text_file.read_text(encoding="utf-8").strip() if args.text_file else None
        if args.text_file and not text:
            raise ValueError("Narration text is empty")
        if args.audio:
            stream_info(args.audio, "audio")
        project = pilot.fresh(args.output.resolve())
        clips = pilot.fresh(project / "raw")
        pir = {"segments": [{"id": "s0001", "narration": text or ""}]}
        audio = project / "s0001.wav"
        if args.audio:
            pilot.check(["ffmpeg", "-v", "error", "-i", args.audio.resolve(), "-vn",
                         "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", audio])
        else:
            mac_poc.generate_voice(pir, model, ref_audio, ref_text, project,
                                   language=LANGUAGES[args.language])
        _, duration = stream_info(audio, "audio")
        if duration < 0.25 or abs(args.video_offset_ms) / 1000 >= duration:
            raise ValueError("Audio is too short for the selected offset")
        mac_poc.animate_scenes(pir, project, reference, checkout, clips,
                              reference_start=args.reference_start,
                              reference_seconds=args.reference_seconds)
        avatar = clips / "s0001.mp4"
        if args.crop:
            crop_report = {"crop": args.crop, "method": "manual"}
        else:
            report_path = project / "crop.json"
            subprocess.run([str(worker), str(pilot.ROOT / "face_crop.py"),
                            str(avatar), str(report_path)], check=True)
            crop_report = json.loads(report_path.read_text(encoding="utf-8"))
        timing = export_face(avatar, audio, project, crop_report, args.video_offset_ms)
        files = ["face.mp4", "face-silent.mp4", "s0001.wav", "raw/s0001.mp4"]
        if args.alpha:
            export_oval_alpha(project / "face-silent.mp4", project / "face-alpha.mov")
            files.append("face-alpha.mov")
        pilot.save_json(project / "face-manifest.json", {
            "schema": "doc2video.face/1", "release": "0.7.0", "profile": args.profile,
            "language": args.language, "audio_source": "provided" if args.audio else "qwen-mlx",
            "reference_start_seconds": args.reference_start,
            "reference_window_seconds": args.reference_seconds,
            "reference_video_sha256": pilot.sha(reference),
            "text_sha256": hashlib.sha256(text.encode()).hexdigest() if text else None,
            "timing": timing, "synthetic_video": True,
            "alpha_matte": {"file": "face-alpha.mov", "method": "fixed oval"} if args.alpha else None,
            "files": {name: pilot.sha(project / name) for name in files},
        })
        print(project / "face.mp4")
    except (OSError, ValueError, KeyError, ImportError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"ERROR: {error}\n")


if __name__ == "__main__":
    main()
