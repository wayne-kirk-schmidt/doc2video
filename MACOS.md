[Repository home](README.md)

# Run the Doc2Video proof of concept on Apple Silicon

This route uses the Mac's built-in GPU through MLX and PyTorch MPS. FFmpeg handles capture conversion and composition. It uses your own QuickTime video as the source for local lip synchronization. Start with the bundled five-second-scale narration, then use the longer sample document. The commands below assume Apple Silicon, macOS 14 or later, and Homebrew.

## 1. Install and test the base pipeline

Run from the unpacked `Doc2Video_Mac_Pilot` directory.

```bash
uname -m
brew install python@3.11 ffmpeg
PYTHON=python3.11 ./setup.sh
.venv/bin/python pilot.py demo -o work/mac-baseline-001
open work/mac-baseline-001/narrated-presentation.mp4
```

`uname -m` should print `arm64`. The baseline uses a generic voice and produces an HTML presentation, an outline, and an MP4. The native Mac inference path uses separate environments for speech and lip sync.

## 2. Capture your reference

In QuickTime Player choose **File → New Movie Recording**. Use a steady front-facing view and hold a neutral expression briefly at the beginning. Read `samples/reference.txt` as written and save the result as `~/Desktop/reference.mov`. Use a transcript that matches your actual recording if you change the wording.

```bash
.venv/bin/python pilot.py capture "$HOME/Desktop/reference.mov" samples/reference.txt   --id wayne-reference-v1 --portrait-at 2 --register-self
```

The command preserves the original, extracts WAV and MP4, and registers the capture with hashes. For an existing compatible pilot capture, reuse its private folder through `--data /path/to/private` and use the corresponding `--profile` ID.

## 3. Provision local workers

Run `bash Doc2Video_Mac_Run.sh --setup-only` from the repository root. It builds on the verified v4 bootstrap and checks the MuseTalk imports and bundled render before returning. For a new checkout it selects the Mac worker revision verified with the earlier Apple M3 run. It keeps existing checkouts and cached weights in place.

Follow [the existing-installation instructions](README.md#reuse-your-working-mac-installation) to run v0.7 with your existing workers, model and private profile.

See [voice model documentation](https://github.com/Neywa-Labs/mlx-audio/blob/main/docs/models/tts/qwen3-tts.md) and the [MuseTalk Mac worker](https://github.com/barnent1/musetalk-mac).

## 4. Render one short personal scene

```bash
.venv/bin/python mac_poc.py samples/mac-first-scene.txt   --model models/qwen-mlx-06b   --musetalk workers/musetalk-mac   -o work/mac-personal-001
open work/mac-personal-001/personal-presentation.mp4
```

The runner writes the document outline, HTML presentation, cloned WAV, avatar clip, and final MP4. Inspect the voice and mouth timing. The first three seconds of the capture supply the source frames that MuseTalk reuses. Review the framing and recording before extending the run.

## 5. Render the full sample or your own document

```bash
.venv/bin/python mac_poc.py samples/document.md   --model models/qwen-mlx-06b   --musetalk workers/musetalk-mac   -o work/mac-full-001
open work/mac-full-001/personal-presentation.mp4
```

Use a fresh output folder for each run. If a stage fails, the generated WAVs and previously written artifacts remain in the attempted output folder. Check the first failing command before starting the longer render.

The capture metadata and MuseTalk's face tracking provide the identity and motion inputs for this proof of concept. The separate phoneme-to-motion research map is optional for rendering. The original pilot README documents MFA, MediaPipe and the mapping join for that experiment. The prior v4 presentation workflow rendered on Apple M3. The new v0.7 face-only path still needs a native Mac check. See [validation](docs/VALIDATION.md).
