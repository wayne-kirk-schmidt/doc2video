# v0.7 validation checklist

[Repository home](../README.md)

## Automated development checks

```bash
bash scripts/validate.sh
python readings/audit.py --espeak -o work/reading-audit.json
```

The first command checks Bash syntax, compiles Python, validates reading anchors and runs the three test suites. The face-only integration test uses an actual synthetic MOV, real FFmpeg processing, an authorized fixture profile and a fixture MuseTalk process. It checks separate AAC and silent exports, manual crop geometry, negative offset, output duration, SHA-256 hashes, a transparent corner and an opaque center in ProRes, and routing external Danish audio without Qwen. These checks do not exercise Apple MLX or MPS.

The v4 log supplied for the previous release records a successful native Apple M3 model run through the final presentation. The new v0.7 face output still requires the acceptance checks below. The test uses the manual crop path. Test automatic MediaPipe cropping on the Mac against a clear single-person capture before judging its reliability.

## Mac acceptance

- [ ] Run the one-sentence face-only command from the root using the working installation.
- [ ] Confirm the original voice stem sounds like you on the held-out English sample.
- [ ] Confirm the square crop holds steady and includes chin, mouth, eyes and forehead.
- [ ] Import `face-alpha.mov` into an alpha-capable editor and overlay it on a contrasting background. Check the matte edges.
- [ ] Compare the raw avatar clip with the final face output at offset zero.
- [ ] Watch three closures on /p/, /b/, or /m/ frame by frame. Note whether the mouth consistently leads, consistently trails, or varies by sound.
- [ ] If lead or lag is consistent, test ±40 or ±80 ms in separate output folders. Keep the offset that improves all three observations. If timing varies, try a neutral reference window and rerun at zero.
- [ ] For each auditioned language, log the stated variety, reference take, accent match, target contrasts missed, rhythm, intelligibility, and whether the listener would accept it as natural speech.
- [ ] Check the raw German, Japanese, Russian, Spanish, French, Mandarin and Korean cases separately before treating them as supported by this particular face pipeline.
- [ ] For Danish, test a fluent recorded WAV via `--audio`. Qwen text mode intentionally rejects Danish.
- [ ] Confirm private captures, model weights, shell logs and generated personal videos are absent from release artifacts and Git.

A normal-duration file does not prove phoneme-level lip sync. Use the separate listening and visual checks above.
