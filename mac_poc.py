"""Generate scene narration and lip-sync clips with native macOS model workers."""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pilot


def generate_voice(pir, model_path, ref_audio, ref_text, output, *, language=None):
    import numpy as np
    import soundfile as sf
    from mlx_audio.tts.utils import load_model

    model = load_model(str(model_path))
    options = {"lang_code": language} if language else {}
    for scene in pir["segments"]:
        print(f"Generating narration for {scene['id']}", flush=True)
        results = list(model.generate(
            text=scene["narration"], ref_audio=str(ref_audio), ref_text=ref_text, **options
        ))
        if not results:
            raise ValueError(f"No audio generated for {scene['id']}")
        rate = results[0].sample_rate
        sf.write(output / f"{scene['id']}.wav",
                 np.concatenate([np.asarray(part.audio).reshape(-1) for part in results]),
                 rate, subtype="PCM_16")


def animate_scenes(pir, voice_dir, source_video, checkout, output, *,
                   reference_start=0, reference_seconds=3):
    # The upstream worker interpolates some paths into shell commands without quoting.
    # Stage media and results in a private workspace with shell-safe filenames.
    with tempfile.TemporaryDirectory(prefix="doc2video-", dir="/tmp") as directory:
        work = Path(directory).resolve()
        video = work / "reference.mp4"
        pilot.check([
            "ffmpeg", "-v", "error", "-ss", str(reference_start), "-i", source_video,
            "-t", str(reference_seconds), "-an",
            "-vf", "scale=640:640:force_original_aspect_ratio=decrease:force_divisible_by=2,fps=25",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", video,
        ])
        config = {}
        for scene in pir["segments"]:
            sid = scene["id"]
            audio = work / f"{sid}.wav"
            shutil.copyfile(voice_dir / audio.name, audio)
            config[sid] = {"video_path": str(video), "audio_path": str(audio),
                           "result_name": f"{sid}.mp4"}
        config_path = work / "inference.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        env = os.environ.copy()
        env.update(PYTORCH_ENABLE_MPS_FALLBACK="1", HF_HUB_OFFLINE="1",
                   TRANSFORMERS_OFFLINE="1")
        subprocess.run([
            str(checkout / ".venv/bin/python"), "-m", "scripts.inference",
            "--inference_config", str(config_path), "--result_dir", str(work / "results"),
            "--unet_model_path", "models/musetalkV15/unet.pth",
            "--unet_config", "models/musetalkV15/musetalk.json",
            "--whisper_dir", "models/whisper", "--version", "v15", "--batch_size", "1",
        ], cwd=checkout / "upstream", env=env, check=True)
        for sid in config:
            clip = work / "results/v15" / f"{sid}.mp4"
            if not clip.is_file():
                raise ValueError(f"MuseTalk did not produce {sid}.mp4")
            if not any(stream["codec_type"] == "video" for stream in pilot.probe(clip)["streams"]):
                raise ValueError(f"Invalid avatar video for {sid}")
            shutil.copyfile(clip, output / clip.name)


def inputs_for_profile(private, profile_id, *, require_voice=True):
    profile_path = private / "profiles" / f"{profile_id}.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    required_scope = {"voice", "avatar"} if require_voice else {"avatar"}
    if not profile["consent"]["authorized"] or not required_scope <= set(profile["consent"]["scope"]):
        raise ValueError(f"The registered profile requires authorization for {sorted(required_scope)}")
    assets = {}
    for key in ("reference", "transcript", "image"):
        info = profile[key]
        path = (private / info["path"]).resolve()
        if not path.is_relative_to(private) or pilot.sha(path) != info["sha256"]:
            raise ValueError(f"Registered profile asset changed: {key}")
        assets[key] = path
    capture_dir = assets["reference"].parent
    mapping = json.loads((capture_dir / "mapping.json").read_text(encoding="utf-8"))
    video = capture_dir / "video.mp4"
    if not video.resolve().is_relative_to(private) or pilot.sha(video) != mapping["files"]["video.mp4"]:
        raise ValueError("Registered capture video changed")
    return assets["reference"], assets["transcript"].read_text(encoding="utf-8").strip(), video


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--profile", default="wayne-reference-v1")
    parser.add_argument("--data", type=Path, default=pilot.ROOT / "private")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--musetalk", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    try:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", args.profile):
            raise ValueError("Invalid profile ID")
        model = args.model.resolve()
        checkout = args.musetalk.resolve()
        for path in (model / "config.json", checkout / ".venv/bin/python",
                     checkout / "upstream/models/musetalkV15/unet.pth"):
            if not path.is_file():
                raise ValueError(f"Missing model or worker asset: {path}")
        ref_audio, ref_text, video = inputs_for_profile(args.data.resolve(), args.profile)
        project = args.output.resolve()
        pir = pilot.prepare(args.document, project)
        voice = pilot.fresh(project / "voice")
        clips = pilot.fresh(project / "avatars")
        generate_voice(pir, model, ref_audio, ref_text, voice)
        animate_scenes(pir, voice, video, checkout, clips)
        pilot.save_json(project / "voice-manifest.json", {
            "profile": args.profile, "mode": "mac-mlx-musetalk",
            "avatar_requested": True,
            "audio": {file.name: pilot.sha(file) for file in voice.glob("*.wav")},
            "avatars": {file.name: pilot.sha(file) for file in clips.glob("*.mp4")},
        })
        print(pilot.compose(project, avatar=True))
        return 0
    except (OSError, ValueError, KeyError, ImportError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"ERROR: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
