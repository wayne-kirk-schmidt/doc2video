#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin="${PYTHON:-python3}"
bash -n setup.sh Doc2Video_Mac_Run.sh
"$python_bin" -m compileall -q pilot.py mac_poc.py face_only.py face_crop.py readings
"$python_bin" readings/audit.py
"$python_bin" -m unittest discover -s tests -v
(cd foundation && "$python_bin" -m unittest discover -s tests -v)
(cd harness && "$python_bin" -m unittest discover -s tests -v)
