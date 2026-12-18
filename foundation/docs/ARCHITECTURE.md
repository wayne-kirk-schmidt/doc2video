# Doc2Video architecture — 0.1.0

## Goal

Translate source material into a presentation without binding the original content to one speaker, language, visual format or rendering vendor. First prove document-to-presentation; later integrate reverse media decomposition and measurable reconstruction.

## Design principles

1. Source, content, delivery, identity and rendering are separate concerns.
2. Preserve source blocks, their order, locators, source digest, transformation history and stable segment IDs.
3. Automatically extracted information is not the same as inferred intent. Track these separately in future contracts.
4. Start extractive; introduce generative planning only behind a reviewed transform. A summary or translation is not a lossless inverse.
5. Audio durations drive the target timeline, not the original language's timestamps.
6. The renderer must fail clearly if it cannot deliver the requested voice/avatar rather than silently falling back.
7. Keep biometric assets outside the repository; require explicit authorization for identity assets and disclose synthetic media.

## PIR contract

`schema_version`: semantic version of the contract. `title`: original source title. `source.filename` and `source.sha256`: original file identity. `source.blocks`: ordered normalized extracted text, with `id`, `locator`, `text` and `heading`. `target`: language, requested voice ID and optional authorized avatar ID. `segments`: ordered presentation units with stable IDs, one source reference in v0.1, immutable `source_text`, mutable `narration`, `slide.title`, `slide.body`, `delivery` and estimated `timing`. `transforms`: ordered explicit patches. The measured output timeline is a separate artifact.

Source blocks are immutable through the supported transform operation; this is source fidelity, not cryptographic tamper protection. To verify against the source, provide the original file. Text normalization means original bytes and layout cannot be reconstructed from the PIR. Store the original file separately, identified by SHA-256.

## Adapter milestones

| Interface | Input | Output | Candidate / plan |
|---|---|---|---|
| Source | Local file | Blocks | Existing file adapters; add URL ingestion and asset extraction |
| Planner | PIR + audience, duration | Reviewed transformation patch | Local or remote LLM with source citations; schema validation |
| Translator | Segment narration and slide strings | Full language patch | Translation model / human review |
| Voice | Segment narration, authorized voice ID | Segment WAV | Qwen3-TTS / Chatterbox |
| Avatar | Segment WAV + authorized identity assets | Segment MP4 | InfiniteTalk / EchoMimic; compare fidelity and hardware cost |
| Composition | Slides + WAV + optional avatar clip | MP4, timing, captions | FFmpeg |
| Reverse ingestion | Original recording | Observed PIR + asset references | ASR, OCR, scene segmentation, alignments |
| Evaluation | Source + target + output | Evidence report | Text coverage, semantic fidelity, pronunciation, A/V sync, identity consent |

The adapter candidates are a roadmap, not installed integrations. Model-specific licensing and deployment constraints must be checked separately.

## Milestones / acceptance gates

- **0.1.0 — deterministic baseline:** document text to PIR to narrated video, preserve extracted source and verify it against original file.
- **0.2.0 — presentation planner:** generate a coherent story arc, concise slides, narrator script, and target duration. Every factual claim must trace to source or be separately attributed. Evaluate on golden documents, not just self-assessed output.
- **0.3.0 — voice and translation:** benchmark licensed voice cloning models with authorized clean recordings; support external WAV and a native adapter; evaluate pronunciation, intelligibility, speaker similarity, translation and target timing.
- **0.4.0 — avatar:** plug in talking-head/upper-body renderer; build short clips, align gestures and overlays, measure visual consistency and lip sync. Support explicit authorization and revocation for identity assets.
- **0.5.0 — reverse:** ingest video, extract observed content, timing, scene assets and speech; re-render without changes, compare original and reconstructed content before transformations.

## Fidelity metrics

Extracted source block coverage (currently exact normalized text per block); source byte identity (SHA-256); content claim precision/recall (later); translation meaning preservation (later); voice intelligibility and speaker similarity (later); audio/video drift (later); render time and memory (later). No claim of perfect reconstruction.
