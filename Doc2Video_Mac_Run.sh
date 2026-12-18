#!/usr/bin/env bash
# Run from Doc2Video_Mac_Pilot, or place this script in that directory.
set -euo pipefail

trap 'printf "Stopped at line %s. See the error above.\n" "$LINENO" >&2' ERR

if [[ ! -f mac_poc.py ]]; then
  cd "$(dirname "${BASH_SOURCE[0]}")"
fi
if [[ ! -f mac_poc.py || ! -x .venv/bin/python ]]; then
  printf '%s\n' 'Run this script from Doc2Video_Mac_Pilot after running setup.sh.' >&2
  exit 1
fi

setup_only=0
case "${1:-}" in
  --setup-only) setup_only=1 ;;
  "") ;;
  *) printf 'Usage: bash Doc2Video_Mac_Run.sh [--setup-only]\n' >&2; exit 2 ;;
esac
if [[ "$#" -gt 1 ]]; then
  printf 'Usage: bash Doc2Video_Mac_Run.sh [--setup-only]\n' >&2
  exit 2
fi

profile=wayne-reference-v1
model_dir=models/qwen-mlx-06b
musetalk_dir=workers/musetalk-mac
if [[ "$setup_only" == 0 && ! -f "private/profiles/$profile.json" ]]; then
  printf 'Missing profile %s. Register the recording with pilot.py capture first.\n' "$profile" >&2
  exit 1
fi

printf '\n%s\n' 'Checking Qwen voice model'
if ! .venv/bin/python -c 'import importlib.util as u; assert all(u.find_spec(n) for n in ("mlx_audio", "soundfile", "huggingface_hub"))'; then
  .venv/bin/python -m pip install mlx-audio soundfile huggingface_hub
fi
if [[ ! -s "$model_dir/config.json" || ! -s "$model_dir/provenance.json" ]]; then
  # Resume an interrupted snapshot download in the same directory.
  .venv/bin/python - "$model_dir" <<'PY'
import json
import sys
from pathlib import Path

from huggingface_hub import HfApi, snapshot_download

repository = "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-bf16"
destination = Path(sys.argv[1])
revision = HfApi().model_info(repository).sha
snapshot_download(repo_id=repository, revision=revision, local_dir=destination)
if not (destination / "config.json").is_file():
    raise SystemExit("Qwen download did not produce config.json")
(destination / "provenance.json").write_text(
    json.dumps({"repository": repository, "revision": revision}, indent=2) + "\n",
    encoding="utf-8",
)
PY
fi

printf '\n%s\n' 'Checking MuseTalk'
mkdir -p workers
if [[ ! -d "$musetalk_dir/.git" ]]; then
  git clone https://github.com/barnent1/musetalk-mac.git "$musetalk_dir"
  git -C "$musetalk_dir" checkout --detach 7fd019315127d7f31e2e7f9853547ddceabbeb6e
fi
(
  cd "$musetalk_dir"
  commit=$(git rev-parse HEAD)
  marker=.doc2video-smoke-tested
  model_sources=upstream/musetalk/models
  mkdir -p "$model_sources"
  upstream_revision=69963839c0cdb66f63a6530c98a329dc3015138b
  source_base="https://raw.githubusercontent.com/TMElyralab/MuseTalk/$upstream_revision/musetalk/models"
  requirements_dir=$(mktemp -d)
  trap 'rm -f "$requirements_dir/requirements-mac.txt" "$requirements_dir/vae.py" "$requirements_dir/unet.py"; rmdir "$requirements_dir"' EXIT

  restore_model_source() {
    local name="$1" expected="$2" actual
    if [[ -s "$model_sources/$name" ]]; then
      return
    fi
    printf 'Restoring missing MuseTalk source file %s\n' "$name"
    curl -fsSL --retry 2 "$source_base/$name" -o "$requirements_dir/$name"
    actual=$(shasum -a 256 "$requirements_dir/$name")
    if [[ "${actual%% *}" != "$expected" ]]; then
      printf 'Checksum mismatch for %s\n' "$name" >&2
      exit 1
    fi
    cp "$requirements_dir/$name" "$model_sources/$name"
  }

  restore_model_source vae.py 6ecde3f4417178d8a9de5ed6045e2a4832efa65189b10b0672cab68efe529d32
  restore_model_source unet.py 05d5dadfde2e726b61d8387a4876336d4dcacc696636e8dcfec69863ce819256

  if [[ ! -x .venv/bin/python ]]; then
    python3.11 -m venv .venv
  fi
  if ! .venv/bin/python -c 'from mediapipe.python.solutions.face_mesh import FaceMesh; import cv2, torch, diffusers, transformers, librosa, omegaconf; from importlib.metadata import version; assert version("huggingface-hub") == "0.30.2"'; then
    sed -e 's/^mediapipe==0\.10\.14$/mediapipe==0.10.21/' \
        -e 's/^opencv-python==4\.9\.0\.80$/opencv-contrib-python==4.9.0.80/' \
        requirements-mac.txt > "$requirements_dir/requirements-mac.txt"
    .venv/bin/python -m pip install -r "$requirements_dir/requirements-mac.txt"
  fi
  # Test the actual inference imports before invoking any weight download.
  (
    cd upstream
    PYTORCH_ENABLE_MPS_FALLBACK=1 ../.venv/bin/python -c 'from scripts import inference'
  )

  missing_weights=0
  for asset in musetalkV15/musetalk.json musetalkV15/unet.pth \
      sd-vae/config.json sd-vae/diffusion_pytorch_model.bin \
      whisper/config.json whisper/pytorch_model.bin whisper/preprocessor_config.json \
      face-parse-bisent/79999_iter.pth face-parse-bisent/resnet18-5c106cde.pth; do
    if [[ ! -s "upstream/models/$asset" ]]; then
      missing_weights=1
      printf 'Missing MuseTalk asset %s\n' "$asset"
    fi
  done
  if [[ "$missing_weights" == 1 ]]; then
    (
      export PATH="$PWD/.venv/bin:$PATH"
      test -x .venv/bin/huggingface-cli
      test -x .venv/bin/gdown
      bash download_weights_mac.sh
    )
  else
    printf '%s\n' 'Reusing all nine local MuseTalk assets'
  fi

  if [[ "$missing_weights" == 1 || ! -f "$marker" || "$(cat "$marker")" != "$commit" ||
        ! -s upstream/results/v15/yongen_yongen.mp4 ]]; then
    bash run_inference.sh configs/inference/smoke.yaml
    test -s upstream/results/v15/yongen_yongen.mp4
    printf '%s\n' "$commit" > "$marker"
  fi
)

if [[ "$setup_only" == 1 ]]; then
  printf "\n%s\n" "Local Mac model setup and smoke test complete."
  exit 0
fi

output=work/mac-personal-001
run_number=1
while [[ -e "$output" ]]; do
  run_number=$((run_number + 1))
  printf -v output 'work/mac-personal-%03d' "$run_number"
done

printf '\nRendering to %s\n' "$output"
.venv/bin/python mac_poc.py samples/mac-first-scene.txt \
  --profile "$profile" \
  --model "$model_dir" \
  --musetalk "$musetalk_dir" \
  -o "$output"

printf '\nVoice: %s\nVideo: %s\n' \
  "$output/voice/s0001.wav" "$output/personal-presentation.mp4"
