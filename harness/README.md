# Doc2Video: Local Model Harness 0.1.0

Infrastructure-first companion to Doc2Video. The harness provisions models, registers permitted identity references, runs independent jobs and records outputs. The existing presentation compiler is unchanged. No agents, API server, Kubernetes, remote inference, auto-publication or biometric samples are bundled.

## Status and verification

| Component | Status |
|---|---|
| Host CLI, job manifests, profile verification, staging, dry run | Tested locally |
| CPU baseline speech (FFmpeg Flite) | Actual execution tested |
| Qwen3-TTS reference-conditioned inference | Adapter and container recipe written against upstream API; untested with downloaded weights |
| Qwen single-speaker fine-tuning / checkpoint inference | Adapter and training-image recipe; requires compatible FlashAttention 2 wheel; untested |
| MFA forced alignment | Adapter and CPU container recipe; untested with real MFA models |
| InfiniteTalk avatar | Adapter and wrapper image recipe; requires a separately built upstream GPU base; untested |
| Motion extraction / rigged-avatar / voice conversion | Next adapters; not implemented |
| Iroha corpus generation, presentation composition | Separate future component / existing Doc2Video |

Seven automated harness tests passed; no Podman, Docker or NVIDIA device was available in the development environment. The actual local baseline generated 3.515 seconds of 24 kHz mono PCM audio. No proprietary service or AI model download was used. This does not establish GPU or container compatibility. Treat container definitions as initial integration recipes; freeze the complete images, dependencies and model assets after validating the target host.

## Architecture

```text
          Operator CLI / job manifest
                      |
        Local profile and asset verification
                      |
             Stage only job inputs
                /       |       \
     Qwen inference   MFA CPU    InfiniteTalk GPU
     Qwen training    aligner    avatar wrapper
                \       |       /
         WAV / TextGrid / MP4 / checkpoints
                      |
         Job result, hashes, elapsed time
```

Model containers are one-shot jobs. Online provisioning (public code and weights) is a distinct action; normal worker jobs use `--network=none`, read-only model mounts, a dedicated job directory, and no additional Linux capabilities. This is a development isolation boundary, not a secure multi-tenant sandbox. Never mount personal recordings during image build or model downloads. Keep private references, copies made for jobs, and trained checkpoints protected and outside Git; revoke access and delete related artifacts when required.

## 1. Host setup and first smoke test

Target Linux host with Python 3.12+, FFmpeg (with Flite), FFprobe, Podman (preferred) or Docker. NVIDIA GPU and compatible host drivers/toolkit are needed for GPU jobs. Check CDI device setup for Podman:

```sh
python harness.py doctor
nvidia-smi
nvidia-ctk cdi list
podman run --rm --device nvidia.com/gpu=all docker.io/library/ubuntu:24.04 nvidia-smi -L
```

Follow the NVIDIA [CDI instructions](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/cdi-support.html) for your installed runtime; SELinux, rootless device permissions and driver versions may need adjustment. Do not solve access failures by routinely running privileged containers. Docker users select `--engine docker` and must have the NVIDIA runtime configured.

CPU smoke test:

```sh
python harness.py run examples/baseline.json
cat private/jobs/baseline-001/result.json
python -m unittest discover -s tests -v
```

The baseline is a generic voice, not the registered person's voice. Re-running a job requires a new job ID, intentionally avoiding destructive overwrite. All manifests are local JSON.

## 2. Provision models (online, no biometric material)

```sh
python -m venv .provision
. .provision/bin/activate
python -m pip install huggingface_hub
mkdir -p models private/utterances
chmod 700 private
python workers/fetch.py Qwen/Qwen3-TTS-12Hz-0.6B-Base models/qwen-base-06b
python workers/fetch.py Qwen/Qwen3-TTS-Tokenizer-12Hz models/qwen-tokenizer
```

`fetch.py` resolves a requested revision into a commit SHA and writes `provenance.json`. For a reproduced deployment pass the previously recorded SHA as `--revision`. An interrupted download can leave a partial directory; review/remove or use a new destination rather than silently treating it as complete. Audit the model card, license and all nested dependencies before using or distributing weights. Models use storage and compute; free software is not free hardware.

Build Qwen from a reviewed commit of its official repository, not from an automatically moving `main`:

```sh
# Resolve upstream HEAD as a candidate, then review/pin that exact commit.
git ls-remote https://github.com/QwenLM/Qwen3-TTS.git HEAD
# Replace the value below with the reviewed full commit SHA.
QWEN_REF=YOUR_REVIEWED_COMMIT_SHA
podman build -f containers/Containerfile.qwen \
  --build-arg QWEN_REF="$QWEN_REF" -t localhost/doc2video-qwen:0.1 .
podman build -f containers/Containerfile.mfa -t localhost/doc2video-mfa:0.1 .
```

These recipes are not fully reproducible until the base image digests and all resolved package versions are pinned. Validate image builds, record image IDs, export lockfiles and capture `pip freeze`/`conda list --explicit` before promoting. Qwen's default dependency resolution must yield a CUDA-compatible PyTorch install; check `torch.cuda.is_available()` on target hardware. The inference adapter uses eager attention to avoid requiring FlashAttention for its initial smoke test.

Provision the English MFA acoustic model and matching dictionary using the [MFA model download documentation](https://montreal-forced-aligner.readthedocs.io/en/stable/user_guide/models/index.html). For example, in a separate online MFA CLI environment run `mfa model download acoustic english_mfa` and `mfa model download dictionary english_us_mfa`; inspect the downloaded artifacts via the MFA model list/cache and copy the actual archive and dictionary into the following exact paths (not merely placeholders):

```text
models/mfa/english_mfa.zip
models/mfa/english_us_mfa.dict
```

Pin and record MFA model versions and checksums. The Japanese worker additionally requires `japanese_mfa.zip`, `japanese_mfa.dict`, matching text tokenization and Japanese dependencies (e.g. Sudachi); Japanese runtime is not yet validated. See [upstream alignment examples](https://github.com/MontrealCorpusTools/Montreal-Forced-Aligner/blob/main/docs/source/first_steps/alignment_example.md).

## 3. Register the first identity (local, private)

Capture your own speech and exact transcript. Start with a short clean reference WAV; the full Iroha corpus is not required for the reference-conditioned baseline. Record the longer calibration set separately for analysis/fine-tuning. Use your own authorized reference image if animation is desired.

```text
private/utterances/reference.wav
private/utterances/reference.txt
private/utterances/portrait.jpg
```

```sh
python harness.py register wayne-v1 \
  --reference utterances/reference.wav \
  --transcript utterances/reference.txt \
  --image utterances/portrait.jpg \
  --authorized --scope voice avatar
```

`--authorized` is an operator attestation, not proof of consent. Register only your own identity or a person who has given specific informed permission; document that permission outside the repository and scope it per operation. Profile references and hashes are checked before every job; changing a reference requires a new versioned profile. This version registers voice and optional portrait in one profile, with independent permission scopes; future schema can decouple those identities further. The registration is not training. Do not publish model weights or speaker recordings. Job folders contain copies of sensitive inputs; protect the entire private workspace and enforce retention/deletion policies.

## 4. Run reference-conditioned speech (no fine-tuning yet)

Edit `examples/speak.json` or make a new job manifest, select a registered profile, local model directory and exact target text:

```sh
python harness.py run examples/speak.json --dry-run
python harness.py run examples/speak.json
```

Output: `private/jobs/voice-001/output.wav`, `job.json`, `result.json` (elapsed time, input/output digests, image ID and status). The dry run validates staged input paths and authorization and prints the container invocation without creating job folders or running models. The model uses a local directory and runtime networking is disabled. No silently substituted cloud backend, voice or avatar.

The WAV is the contract with Doc2Video: use a segment-ID-named WAV as input to its existing composition command. Scale from one utterance to scenes after the first result is verified. To try CPU Qwen inference, set `gpu: false`; CPU compatibility and throughput have not been measured.

## 5. Align known text with recorded or generated speech

Copy the actual text spoken by the target WAV to `private/utterances/target.txt`; the example alignment manifest uses this known transcript and output from the preceding Qwen job. Then run:

```sh
python harness.py run examples/align.json --dry-run
python harness.py run examples/align.json
```

Output: time-aligned MFA TextGrid(s) under the job's `aligned/` directory. The next component converts TextGrid into the PER tracks and calculates phone coverage. Independently inspect alignment failures, pronunciation differences, and OOV words. No claim of alignment accuracy is made merely because a file is generated.

## 6. Optional: create a fine-tuned model

Do this after evaluating the reference-conditioned baseline. Qwen's upstream single-speaker training scripts currently use BF16 and FlashAttention 2, so the training image extends the inference image and **requires a trusted, matching FlashAttention 2 wheel**, prepared/validated for the resolved PyTorch/CUDA/Python/architecture combination. See [upstream fine-tuning](https://github.com/QwenLM/Qwen3-TTS/blob/main/finetuning/README.md). Build in a dedicated GPU-capable environment:

```sh
mkdir -p wheels
# Place the reviewed compatible flash_attn wheel in wheels/.
podman build -f containers/Containerfile.qwen-train -t localhost/doc2video-qwen-train:0.1 .
```

Training dataset example (`private/utterances/train.json`):

```json
[
  {"audio":"utterances/take-001.wav","text":"The exact words spoken.","split":"train"},
  {"audio":"utterances/take-002.wav","text":"A separate training sentence.","split":"train"}
]
```

Exclude held-out evaluation data, obtain authorization for each recording, and ensure all input takes belong to the registered speaker. The harness checks split labels and file validity, but cannot establish speaker identity or detect split contamination from metadata alone. It creates Qwen's JSONL in the job folder, runs `prepare_data.py` then `sft_12hz.py`, writes `checkpoints/` and retains the run details. Example hyperparameters are exploratory, not optimized.

```sh
python harness.py run examples/train.json --dry-run
python harness.py run examples/train.json
```

Review checkpoints on unseen utterances before promoting. An approved checkpoint can be copied to a restricted directory beneath `models/` (never public Git); point a new speak manifest at that directory, set `"mode":"checkpoint"`, keep the same speaker/profile ID used for training, and use a new job ID. Checkpoint format, inference, and compatibility require real GPU validation. Do not overwrite the original model.

## 7. Avatar worker (separate GPU environment)

InfiniteTalk requires a distinct CUDA/PyTorch/FlashAttention stack. Its [official installation instructions](https://github.com/MeiGen-AI/InfiniteTalk#quick-start) specify Python 3.10, Torch 2.4.1/CUDA 12.1 and other version-sensitive dependencies. Create a tested upstream-compatible image with the pinned repository installed at `/opt/InfiniteTalk`, executable `python` on PATH, FFmpeg, matching CUDA and installed dependencies. The wrapper is deliberately **not** a complete upstream build recipe; GPU dependency integration remains a first host-side task. Extend that image:

```sh
podman build -f containers/Containerfile.avatar \
  --build-arg AVATAR_BASE=localhost/infinitetalk-validated:local \
  -t localhost/doc2video-avatar:0.1 .
```

Provision these reviewed model repositories separately (very large downloads; audit the desired revisions):

```sh
python workers/fetch.py Wan-AI/Wan2.1-I2V-14B-480P models/wan-base
python workers/fetch.py TencentGameMate/chinese-wav2vec2-base models/wav2vec-base
python workers/fetch.py MeiGen-AI/InfiniteTalk models/infinitetalk
```

Verify the encoder and weight file names expected by your pinned InfiniteTalk checkout, including its documented encoder revision for the safetensors file. Ensure only the required model assets are used. Start with a very short WAV (10 seconds or less). Edit `examples/avatar.json` as required; it mounts only the selected profile photograph and audio into the job.

```sh
python harness.py run examples/avatar.json --dry-run
python harness.py run examples/avatar.json
```

Output: `avatar.mp4` and result metadata if successful. The adapter invokes upstream single-person image+audio generation and checks for audio/video streams with FFprobe. Real identity consistency, synchronization and rendering rates are not validated. No gesture retargeting included. EchoMimicV3/Blender are candidate independent adapters with the same job contract.

## 8. Acceptance gates / next milestones

1. Host and GPU health checks; container build, dependency lock and model inventory with licenses.
2. Run short real Qwen clone sample; independently assess intelligibility and speaker similarity.
3. Run MFA on the known utterance; inspect word/phone boundaries and OOV handling.
4. Run first short authorized avatar clip; assess lip synchronization and visual identity.
5. Fine-tuning only if baseline is insufficient; compare held-out results and retain versioned checkpoints.
6. Implement Iroha corpus coverage, motion tracking and conversion adapters. Compare original audio plus avatar and original performance plus converted voice separately.
7. Connect scene-level outputs to Doc2Video. No presentation or publishing work until performance models are independently reliable.

This repository includes no licensed third-party models/code beyond original wrappers and recipes. Select the project's distribution license before publishing. Upstream model/data and dependency licenses are independent; NVIDIA CUDA is vendor-specific. See Doc2Video Performance Architecture v0.2 for the broader design and research references.
