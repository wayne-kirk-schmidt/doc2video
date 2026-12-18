# Iroha-inspired reading packs

[Project README](../README.md)

Each pack has nine short reference prompts and one held-out audition. Prompts target common and easily missed contrasts while using ordinary vocabulary. Pick one target variety per recording session. Follow the language's normal rhythm and pronunciation. If you need a pronunciation guide, ask a fluent speaker for a read-through before recording. Do not read headings, prompt IDs, or target notes aloud.

| Pack | Target variety | Reading sheet |
|---|---|---|
| English | General American | [English](en/README.md) |
| Japanese | Standard Tokyo Japanese | [Japanese](ja/README.md) |
| German | Standard German, Germany | [German](de/README.md) |
| Russian | Standard Russian | [Russian](ru/README.md) |
| Spanish | Central Peninsular, with distinción and yeísmo | [Spanish](es/README.md) |
| French | Standard metropolitan French | [French](fr/README.md) |
| Chinese | Standard Mandarin, simplified script | [Mandarin](zh/README.md) |
| Danish | Standard Danish, Copenhagen-oriented | [Danish](da/README.md) |
| Korean | Contemporary standard Seoul Korean | [Korean](ko/README.md) |

## Record and evaluate

1. Record one language at a time. Use that folder's `reference.txt` as the exact transcript when reading the whole file. Correct the transcript if the actual recording differs. Keep the take private.
2. Record `holdout.txt` separately and leave it out of the voice reference. For a short cloning reference, record a contiguous subset and supply a transcript containing precisely those lines.
3. Synthesize the held-out passage, or lip-sync its human recording with `--audio`. Ask a fluent listener to check specific contrasts, accent, rhythm and intelligibility. Reference conditioning can preserve speaker characteristics. It cannot guarantee native pronunciation or certify phonetic coverage.
4. For complete coverage, approve a dialect-specific inventory and record any missing contrasts identified by a fluent reviewer or an aligner. Recheck the held-out material after adding prompts.

The `catalog.json` ties utterance IDs to written anchors and pronunciation targets. Run the text integrity audit with `python readings/audit.py`. Optional `python readings/audit.py --espeak -o work/reading-audit.json` records machine IPA predictions by utterance for review. Check that the installed eSpeak NG build provides the listed voices. This is a G2P inspection aid. It neither measures the recorded utterances nor checks every phoneme, allophone, or stress/tonal context.

Danish text is included for capture and testing. The selected Qwen model does not list Danish. Provide a Danish WAV with the face-only command's `--audio` mode. This path uses the supplied voice directly.

For independent phonetic reference and audio, consult the [IPA chart](https://www.internationalphoneticassociation.org/content/chart) and [Illustrations of the IPA](https://www.internationalphoneticassociation.org/content/audio-files-illustrations-ipa-public). For implementation references, see [eSpeak NG's language list](https://github.com/espeak-ng/espeak-ng/blob/master/docs/languages.md) and [Qwen3-TTS supported languages](https://github.com/QwenLM/Qwen3-TTS#introduction).
