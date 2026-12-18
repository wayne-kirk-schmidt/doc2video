# Dependencies and provenance

[Repository home](../README.md)

- [MuseTalk Mac port](https://github.com/barnent1/musetalk-mac), audited at `7fd019315127d7f31e2e7f9853547ddceabbeb6e`. Fresh bootstrap selects that revision and reuses an existing checkout in place.
- [Official MuseTalk source snapshot](https://github.com/TMElyralab/MuseTalk/tree/69963839c0cdb66f63a6530c98a329dc3015138b). Bootstrap fetches only the omitted VAE and UNet source files and verifies their hashes before installation.
- [Qwen MLX weight conversion](https://huggingface.co/mlx-community/Qwen3-TTS-12Hz-0.6B-Base-bf16). The downloader records the resolved revision. Existing local weights can be reused.
- [MLX Audio](https://github.com/Neywa-Labs/mlx-audio) and [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS). The face command passes MLX Audio's Qwen `lang_code` for the selected language. Pronunciation claims require separate listening tests.
- [FFmpeg](https://ffmpeg.org/legal.html), OpenCV, MediaPipe and Pillow. Native face inference uses PyTorch MPS. Check each license and model card before redistribution or commercial deployment.

The delivered ZIP contains the project source and original reading prompts. Choose an outbound project license before publishing. Third-party projects and checkpoints retain their own terms.
