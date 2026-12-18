# Doc2Video — Presentation Compiler

**Version 0.1.0 · Foundation / working prototype**

One source, many presentations. Decompose a document into a portable, versioned presentation representation; transform content and delivery; compose a new presentation; verify provenance and source coverage.

Companion concept to `utube2doc`. The presentation compiler is the core; voice cloning and avatar animation are replaceable rendering targets.

## Status

| Component | 0.1.0 |
|---|---|
| Local source adapters: Markdown, text, saved HTML/blog, DOCX, PPTX, text-based PDF | Implemented, tested |
| Canonical presentation IR (PIR) and source block locators | Implemented |
| Extractive deterministic segmentation | Implemented |
| Explicit narration, slides and target transformation patches | Implemented |
| HTML presentation with source references | Implemented |
| Narrated 720p MP4 and measured timeline | Implemented, FFmpeg Flite baseline English or supplied segment WAVs |
| Model-written scripts, translation, voice clone, avatar rendering | Planned; no model dependencies bundled |
| Reverse video decomposition / fidelity assessment | Planned |

The first release prioritizes **working interfaces and provenance**, not cinematic quality. Extraction preserves normalized text, not original layout, illustrations, fonts, gestures or all document semantics. Blog pages are saved locally as HTML first; there is no live URL fetcher yet. PDFs with scanned text need OCR. There is no automatic semantic verification of rewrites or translations.

## Quick start

Python 3.10+; video requires Pillow, FFmpeg with H.264/AAC encoders and Flite support (or external WAVs), FFprobe, and an appropriate installed font. Optional PDF, PowerPoint and Word dependencies are not needed for text/HTML.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[formats,video]'
python -m doc2video --help
python -m doc2video build examples/demo.md -o out --video
python -m doc2video verify out/presentation.pir.json --source examples/demo.md
```

The first command may be run from the unpacked repository without installing the package if dependencies are already available. On Windows activate with `.venv\Scripts\activate`.

Outputs:

- `presentation.pir.json` — canonical representation, source locators, SHA-256, target settings
- `presentation.html` — standalone readable presentation with expandable narration and source references
- `presentation.mp4` — narrated, 1280×720, H.264/AAC presentation when `--video` is requested
- `presentation.timeline.json` — segment durations based on generated audio/video

A pre-rendered 29-second demonstration is in `examples/output/`.

## Contract-oriented workflow

```sh
# 1. Parse and compile source.
python -m doc2video decompose examples/demo.md -o out/source.pir.json
# 2. Explicitly transform narration or rendering targets.
python -m doc2video transform out/source.pir.json --patch examples/transform.json -o out/transformed.pir.json
# 3. Render the desired representation.
python -m doc2video compose out/transformed.pir.json --format html -o out/transformed.html
# 4. Verify retained source integrity and coverage.
python -m doc2video verify out/transformed.pir.json --source examples/demo.md
```

A complete illustrative Japanese patch is included:

```sh
python -m doc2video transform out/source.pir.json --patch examples/transform-ja.json -o out/ja.pir.json
python -m doc2video compose out/ja.pir.json -o out/ja.html
```

Changing language requires replacing narration, title and body for every segment. This prevents us from mislabeling untranslated content as translated. The source title and retained source text remain in their original language. The translation is illustrative and needs review by a fluent speaker.

## Connect a voice model without changing the core

The external audio boundary is a directory containing one WAV per segment, named by segment ID (`s0001.wav`, `s0002.wav`, etc.). The renderer takes timing from these files. A Qwen3-TTS or Chatterbox adapter can emit this contract using authorized voice references. No cloned voice is included. Verify the supplied speech corresponds to each narration segment before composition.

```sh
python -m doc2video compose out/transformed.pir.json --format mp4 --audio-dir ./private/audio -o out/presentation.mp4
```

Non-English or nonbaseline voices require supplied WAVs; non-null avatars are explicitly rejected by the current MP4 renderer. Video rendering uses Latin-oriented font defaults; add appropriate language fonts and validate text shaping before multilingual video production.

## Architecture

```
Source document / blog / deck
       |
       v
  DECOMPOSE  --> source blocks + locators + content hash
       |
       v
  PIR 0.1.0  --> source + narration + slide + delivery + target
       |
       v
  TRANSFORM  --> reviewed patch + immutable source + history
       |
       v
  COMPOSE    --> HTML | WAV boundary + FFmpeg -> MP4
       |
       v
  VERIFY     --> source coverage, identity, timeline and later fidelity
```

See `docs/ARCHITECTURE.md` for boundaries and next milestones.

## Acceptance tests

```sh
python -m unittest discover -s tests -v
```

Dependencies are optional and affected format tests skip if absent. The development environment passed all current tests with the format dependencies installed. The sample MP4 was generated and inspected locally. Run these tests in your own target environment before release.

## Governance

Retain original assets privately. Review transformed content for fidelity, retain attribution, and use only authorized voice and visual identity assets. Label synthetic presentations. Do not publish raw biometric references or speaker model checkpoints. Audit model code, weights, data and dependencies independently for licensing. Repository distribution license is left for the owner to select; third-party packages have their own terms (including PyMuPDF's licensing).
