#!/bin/bash
cd "$(dirname "$0")"
set -e
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo "Installation terminée. Lancez Lancer.command."
