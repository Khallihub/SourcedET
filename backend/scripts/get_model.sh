#!/bin/sh
# Download the embedding model (135 MB) once, to where app/config.py looks for it.
set -e
dir="${EMBED_MODEL_DIR:-$HOME/.cache/zena-models/e5-small}"
base=https://huggingface.co/Xenova/multilingual-e5-small/resolve/main
mkdir -p "$dir/onnx"
for f in tokenizer.json onnx/model_int8.onnx; do
  [ -s "$dir/$f" ] || { curl -fL -o "$dir/$f.part" "$base/$f" && mv "$dir/$f.part" "$dir/$f"; }
done
