#!/usr/bin/env bash
# Step 5: merge the adapter, convert the model to GGUF (Q4_K_M) and add it to Ollama.
#
#     bash training/export_gguf.sh
#
# Ollama does the conversion, so llama.cpp is not needed. The merged model takes
# 8 GB of disk space while this runs, and Ollama needs as much again for a moment.
set -euo pipefail
cd "$(dirname "$0")"

NAME="${1:-chess-coach-qwen}"
PYTHON=.venv/bin/python
[ -x "$PYTHON" ] || PYTHON=.venv/Scripts/python.exe

"$PYTHON" merge.py
(cd output && ollama create "$NAME" --quantize q4_K_M -f Modelfile)
rm -rf output/merged
ollama show "$NAME"
echo "Set OLLAMA_MODEL=$NAME in .env and restart the app to use it."
