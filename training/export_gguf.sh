#!/usr/bin/env bash
# Step 5: merge the adapter, convert the model to GGUF (Q4_K_M) and add it to Ollama.
#
#     LLAMA_CPP=path/to/llama.cpp LLAMA_QUANTIZE=path/to/llama-quantize bash training/export_gguf.sh
#
# Ollama can no longer compress a model like this itself, so this needs llama.cpp
# (tested with b13370): the source code for the converter, and the program
# llama-quantize from the release of the same name. Both are on
# https://github.com/ggml-org/llama.cpp/releases. Needs about 20 GB of disk space
# for a moment; the finished model takes 2.5 GB.
set -euo pipefail
: "${LLAMA_CPP:?Set LLAMA_CPP to the folder with convert_hf_to_gguf.py}"
: "${LLAMA_QUANTIZE:?Set LLAMA_QUANTIZE to the program llama-quantize}"
cd "$(dirname "$0")"

NAME="${1:-chess-coach-qwen}"
PYTHON=.venv/bin/python
[ -x "$PYTHON" ] || PYTHON=.venv/Scripts/python.exe

"$PYTHON" merge.py
PYTHONPATH="$LLAMA_CPP/gguf-py" "$PYTHON" "$LLAMA_CPP/convert_hf_to_gguf.py" output/merged --outtype f16 --outfile output/model-f16.gguf
rm -rf output/merged
"$LLAMA_QUANTIZE" output/model-f16.gguf output/model-q4_K_M.gguf Q4_K_M
rm output/model-f16.gguf
(cd output && ollama create "$NAME" -f Modelfile)
rm output/model-q4_K_M.gguf
ollama show "$NAME"
echo "Set OLLAMA_MODEL=$NAME in .env and restart the app to use it."
