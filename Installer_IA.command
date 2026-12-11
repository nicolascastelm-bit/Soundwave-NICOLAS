#!/bin/bash
cd "$(dirname "$0")"
set -e
source .venv/bin/activate
python -m pip install "torch==2.5.1" "torchaudio==2.5.1" demucs
