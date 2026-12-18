# doc2video v0.7.0

<img src="assets/doc2video-logo.jpg" alt="doc2video logo showing a document turning into a video" width="600">

Want to make a presentation that you can turn into a video? In your voice? With your speaking? Without using a green screen?
Welcome to doc2video, the tools that can turn what you write into a video.

## Start here

- [Reuse the Mac installation that already worked](#reuse-your-working-mac-installation)
- [Fresh Apple Silicon installation](MACOS.md)
- [Nine Iroha-inspired reading packs](readings/README.md)
- [Lip-sync validation and troubleshooting](docs/VALIDATION.md)
- [Original presentation pilot](PILOT.md)

## Reuse your working Mac installation

Unzip this release next to your existing pilot. 
From the new v0.7 directory, point `OLD_PILOT` to the old directory. 
Its existing Python environment, weights, worker, and private profile are reused in place. 
The command writes results under the new directory.

```bash
OLD_PILOT="$(cd ../Doc2Video_Mac_Pilot && pwd -P)"

"$OLD_PILOT/.venv/bin/python" face_only.py \
  --text-file samples/mac-first-scene.txt --language en \
  --data "$OLD_PILOT/private" \
  --model "$OLD_PILOT/models/qwen-mlx-06b" \
  --musetalk "$OLD_PILOT/workers/musetalk-mac" \
  --alpha -o work/face-001
```

Use the full path to your installed pilot if the directories are elsewhere. 
The default profile is `wayne-reference-v1`. Use `--profile` for a different, authorized identity. 
Use a new output directory for each render and keep rendered faces, voices and profile files private.

## Reusable output

| Output | Use |
|---|---|
| `face.mp4` | Square face crop with the original scene voice embedded, H.264/AAC |
| `face-silent.mp4` | Same crop without audio, for composition |
| `s0001.wav` | Clean audio stem, separate from any video |
| `face-alpha.mov` | Optional silent ProRes 4444 with a fixed oval matte, via `--alpha` |
| `raw/s0001.mp4` | Uncropped MuseTalk output for comparison |
| `face-manifest.json` | Timing, crop geometry, model-input identity, and hashes for handoff |

The square is estimated from real face landmarks across sampled frames and stays fixed to prevent crop jitter. 
Use `--crop X:Y:WIDTH:HEIGHT` with even pixel values to override it. The oval matte clears the area outside the oval. 
Background pixels inside the oval remain visible. The clips are reusable rendered media. 
A downstream product that needs editable expressions, a tracked mask, or a 3D mesh will need a separate adapter.

For a voiced clip from existing audio, substitute `--audio /path/to/recording.wav --language da` for `--text-file ... --language en`. 
This routes the supplied audio directly into MuseTalk after PCM normalization. It also lets us test lip sync independently of Qwen.

## Improve timing one variable at a time

- **Reference motion.** Select a steady, front-facing interval with `--reference-start SECONDS` and `--reference-seconds SECONDS`.
- The old behavior uses the first three seconds. A quiet, neutral pose is a useful comparison against source footage that already contains speech.
- **Offset.** Compare at zero offset first. If the mouth consistently leads, use `--video-offset-ms 80` to delay the picture.
- If it consistently trails, try `--video-offset-ms -80`. At 25 fps, one frame is 40 ms.
- The compositor preserves the source WAV and checks final durations.
- **Articulation.** A timing offset cannot repair inconsistent mouth shapes or expressions.
- Compare the raw clip and face-only export, then inspect closure on sounds such as /p/, /b/, and /m/ in the native-language audition.
- Record your finding in the [validation checklist](docs/VALIDATION.md).

## Repository layout

- `readings/` contains per-language reading sheets, exact UTF-8 recording transcripts, held-out audition lines and a machine-readable catalog.
- `foundation/` and `harness/` retain the presentation and model-worker contracts. See their READMEs.
- `scripts/validate.sh` runs local validation. The GitHub workflow runs the CPU/fixture checks when the repository is pushed.
- `MACOS.md` describes local model installation. `Doc2Video_Mac_Run.sh --setup-only` inherits the successful v4 recovery logic.

## GitHub

This source ZIP is laid out for a repository named `doc2video`. 
Extract it and upload the files and folders at the top level to the repository root, including the hidden `.github` directory and `.gitignore` file. 
The workflow under `.github/workflows/` runs the CPU and fixture checks. 
The setup script fetches the weights, worker and upstream modules separately. 
See [dependencies and provenance](docs/DEPENDENCIES.md).

License
=======

Copyright 2026 

* Wayne Kirk Schmidt (wayne.kirk.schmidt@gmail.com)

Licensed under the Apache 2.0 License (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    license-name   Apache 2.0 
    license-url    https://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

Application: [Apache 2.0](LICENSE). Third-party libraries and downloaded models retain their own licenses; 
verify individual model terms before redistribution or commercial use. Models and media are not bundled. 

See [third-party notes](THIRD_PARTY.md).

Support
=======

Feel free to e-mail me with issues to: 

+   wayne.kirk.schmidt@gmail.com
+   [LinkedIn](https://www.linkedin.com/in/waynekirkschmidt)

I will provide "best effort" fixes and extend the scripts.
