[Repository home](README.md) · [Apple Silicon guide](MACOS.md)

# Doc2Video Pilot — 0.1.0

**Goal:** a repeatable first acceptance test: read a known transcript into QuickTime, extract audio and video, register an authorized identity, align speech and face observations, ingest a document, produce a table of contents and presentation, synthesize narration in the registered voice, and render a speaking avatar alongside it.

This package integrates the earlier Doc2Video foundation and model harness as separate, copied components. It does not modify the existing repositories. The core workflow has been exercised with generic speech and synthetic video fixtures. No personal recordings or model weights are bundled. GPU model workers and face-tracking inference remain **unvalidated**. The generated demonstration is baseline narration, not Wayne's voice or avatar. PPTX is supported as an input; the pilot presentation output is HTML and MP4, not editable PowerPoint yet.

## Start here — Mac, no GPU required

QuickTime is used only to capture your own audio and video. The local build uses FOSS Python/FFmpeg components; the macOS built-in `say` voice is an optional non-FOSS baseline if your FFmpeg build lacks Flite. A GPU-capable Linux system is recommended for the currently packaged Qwen and InfiniteTalk production workers. Do not assume a Mac Podman VM provides NVIDIA GPU access.

1. Unzip the package and open Terminal in `Doc2Video_Pilot`.
2. Install Python 3.11+ and FFmpeg if absent (for example, `brew install python@3.12 ffmpeg` on a Mac with Homebrew). No system packages are installed by our script.
3. Run:

```sh
./setup.sh
source .venv/bin/activate
python pilot.py demo -o work/demo-001
```

This runs without downloading any AI weights. It installs normal Python dependencies into a local virtual environment. `work/demo-001` contains the local output.

Outputs: `table-of-contents.md`, `outline.json`, `presentation.pir.json`, `presentation.html`, `narration.txt`, scene WAVs, `voice-manifest.json`, `narrated-presentation.mp4`, and its measured timeline. The sample narrative uses the three Build for Change principles. Inspect the HTML presentation and listen to the MP4. It is extractive, not an LLM-designed narrative; no source claim is fabricated.

## Gate 1 — capture yourself with QuickTime

Open `samples/reference.txt` (short, approximately 15–20 seconds). In QuickTime Player: **File > New Movie Recording**, select your camera and microphone, then record yourself speaking the entire reference text exactly as written. Save as `reference.mov`. Use even lighting, a stable camera at eye level, a clean background, and no background music. Start and finish with a brief silent beat; avoid turning away. Review for clipping, framing, and changes to the script. If you change a word, update the transcript to match what you actually said before capture. No invented transcript/recording correspondence.

[Apple QuickTime movie recording instructions](https://support.apple.com/guide/quicktime-player/qtp356b55534/mac)

```sh
python pilot.py capture ~/Desktop/reference.mov samples/reference.txt \
  --id wayne-reference-v1 --portrait-at 2 --register-self
```

`--register-self` is explicit self-authorization for your own voice and image only; never use it for someone else's recording. For another subject obtain specific consent and use the harness registration workflow. Review `private/captures/wayne-reference-v1/portrait.jpg`; if the frame is poor, create a **new versioned capture ID** with a better timestamp. Do not overwrite a registered identity. No network services receive these identity assets.

Outputs under `private/captures/wayne-reference-v1`:

| File | Purpose |
|---|---|
| `original.mov` | Preserved synchronized camera/mic recording |
| `audio.wav` | Normalized 24 kHz PCM reference audio |
| `video.mp4` | Derived H.264 video proxy |
| `portrait.jpg` | Visual reference at operator-selected time |
| `transcript.txt` | Exact known reference transcript |
| `mapping.json` | Recorded metadata, hashes, durations and initial track association |

`private/profiles/wayne-reference-v1.json` references authorized voice and image assets and their hashes. This is reference conditioning, **not a newly trained biometric model**. No 15-minute dataset is needed to try the baseline voice clone.

### Longer calibration (optional, recommended after the first short take)

Read `samples/calibration.txt` into a second QuickTime recording. It covers varied sounds, emphasis, numbers and technical delivery, but is not a validated exhaustive Iroha corpus. `samples/heldout.txt` is a separate evaluation reading; keep it out of training. Capture each as separate clips with their own IDs (without `--register-self` unless intentionally registering a separate profile):

```sh
python pilot.py capture ~/Desktop/calibration.mov samples/calibration.txt --id wayne-calibration-v1
python pilot.py capture ~/Desktop/heldout.mov samples/heldout.txt --id wayne-heldout-v1
```

Start short; expand the corpus using measured phoneme and context gaps rather than rerecording arbitrary text. The long-term Iroha generator is still a separate development task.

## Gate 2 — local model host and phone/face mapping

On the GPU-capable **Linux** host, follow `harness/README.md` to provision Qwen3-TTS weights, the MFA model/dictionary, and the InfiniteTalk environment. Build the provided containers from within `harness/` exactly as described (including the reviewed Qwen commit SHA and an upstream-compatible InfiniteTalk base image). The wrapper requires an upstream-built base; it is not a turnkey GPU install. Use an authorized local transfer of the package and the private capture directory to your own host. Never put captures in Git or on a public storage service. Keep the `private/` and `models/` layout consistent. The pilot defaults to **top-level** `private/` and `models/`, while harness's standalone instructions default to its own folders: provision models at the pilot top level (e.g. `python harness/workers/fetch.py ... models/qwen-base-06b` from the pilot root), not in `harness/models/`. Use `--data` and `--models` before the pilot verb if using other paths. Model downloads and builds are explicit online operations; normal model jobs disable network access.

Check host:

```sh
python pilot.py doctor
```

Align the reference after installing the English MFA model and dictionary:

```sh
python pilot.py align wayne-reference-v1 --id align-wayne-ref-001
```

This creates `private/jobs/align-wayne-ref-001/aligned/utterance.TextGrid` (path may vary by MFA output layout). Inspect and correct failed alignment and unknown pronunciations before using the result.

Optional face measurement (separate environment): obtain the appropriate Face Landmarker `.task` model from the [MediaPipe project](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker), record its hash/license, and put it in `models/face_landmarker.task`. Install a supported Python/MediaPipe build separately; no need for a GPU for this tracker.

```sh
python3 -m venv .motion-venv
.motion-venv/bin/python -m pip install mediapipe numpy
.motion-venv/bin/python motion.py private/captures/wayne-reference-v1 \
  --model models/face_landmarker.task
```

Produces frame-relative landmark and blendshape observations, with a model hash and detection statistics. The timestamps are on a derived constant-rate proxy grid, not original QuickTime frame timestamps. Review the video/audio offset (video first frame vs extracted audio first sample); a zero offset must be verified, not assumed. For checked zero offset:

```sh
python map_tracks.py --textgrid private/jobs/align-wayne-ref-001/aligned/utterance.TextGrid \
  --motion private/captures/wayne-reference-v1/motion.jsonl --offset 0 \
  -o private/captures/wayne-reference-v1/phone-motion.json
```

The offset convention is `video time = audio time + offset`. This joins phone intervals to visually observed frames, giving a concrete initial performance mapping. It does not assert a one-to-one phoneme-viseme relationship, automatically calibrate residual drift or train a visual identity. For accurate calibration, inspect offsets and manually evaluate against the original recording. The mapping is for evidence/experiments; InfiniteTalk currently consumes reference image and speech waveform, not our explicit motion track. MFA and MediaPipe inference still need real-model validation on your machine.

## Gate 3 — document to presentation

```sh
python pilot.py prepare samples/document.md -o work/wayne-demo-001
```

Replace the sample with a Markdown, text transcript, saved blog HTML, DOCX, PPTX or text-based PDF. Structure comes from original headings or deterministic fallback labels. Review the generated outline and narration before running speech synthesis. The source hash and original extractive blocks are retained; headings and narration are rendered as scenes. No automatic translation, external LLM or YouTube publication is called.

## Gate 4 — synthesize and animate your presentation

Generate voice only first (requires a tested Qwen container, local model and profile):

```sh
python pilot.py narrate work/wayne-demo-001 --profile wayne-reference-v1 --prefix wayne-demo-001
python pilot.py compose work/wayne-demo-001
```

The result is `narrated-presentation.mp4`, narrated with the model-conditioned voice if successful, without an avatar. Verify the voice and all source facts. Then create a fresh project for the next gate, avoiding accidental overwrite:

```sh
python pilot.py prepare samples/document.md -o work/wayne-demo-002
python pilot.py narrate work/wayne-demo-002 --profile wayne-reference-v1 \
  --prefix wayne-demo-002 --avatar
python pilot.py compose work/wayne-demo-002 --avatar
```

This invokes Qwen and InfiniteTalk once per scene using the same registry ID, producing individual WAVs and speaking-avatar video clips. The compositor uses the original scene WAV as its audio (never mixes duplicate avatar speech), places the avatar beside presentation text, and rejects large avatar/audio duration mismatches. It cannot prove lip synchronization from duration alone. The final file is `personal-presentation.mp4`, labeled synthetic avatar and generated presentation. If any worker fails the command stops; inspect job `result.json` and retry under a new job prefix and project folder. No fallback to a generic or static avatar can silently masquerade as the requested speaker.

A full GPU run can be slow, particularly with the 14B video base; start with a one-sentence document to establish the first successful clip. Use the documented voice-only path to validate before the expensive animation path. No automatic fine-tuning is required. Fine-tuning is available as an experimental harness worker only after held-out evaluation.

## Acceptance tests

```sh
python -m unittest discover -s tests -v
(cd foundation && python -m unittest discover -s tests -v)
(cd harness && python -m unittest discover -s tests -v)
```

The development environment had FFmpeg, Python and Pillow but no Podman/Docker/CUDA, personal recordings or model assets. Tests cover file extraction from synthetic MOV, table of contents, generic audio, MP4 generation, mock video overlay, phone interval/frame join, original foundation coverage and the harness contracts. A successful mock overlay proves composition, not real avatar quality. Validate actual models and hardware on the intended host. No model/license audit has been completed for redistribution.

## Future stages

Measured phonetic coverage generator; exact timestamp alignment across variable-rate video and audio; portable PER with observed gestures; native PowerPoint output; narrative planning; multilingual voice/visual evaluation; approved publication. Keep model, identity and job stores separate, and preserve the original QuickTime recordings privately. Never publish without reviewing output and synthetic-media disclosure.

See [validation](docs/VALIDATION.md) for the release checks.

For Apple Silicon and native MLX/MPS inference, start with [MACOS.md](MACOS.md).
