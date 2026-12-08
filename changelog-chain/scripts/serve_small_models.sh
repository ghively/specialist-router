#!/usr/bin/env bash
# Start the two small models exactly as in results/real-cpu: llama-cpp-python 0.3.38, context 4096,
# its default thread count (half the CPU cores each), reader on :8081 and writer on :8082.
# Temperature 0 is set per request by the benchmark. Usage: scripts/serve_small_models.sh [models_dir]
set -euo pipefail
dir=${1:-models}
python -m llama_cpp.server --model "$dir/qwen2.5-3b-q4km.gguf"  --port 8081 --n_ctx 4096 > reader-server.log 2>&1 &
python -m llama_cpp.server --model "$dir/llama3.2-3b-q4km.gguf" --port 8082 --n_ctx 4096 > writer-server.log 2>&1 &
for port in 8081 8082; do
  until curl -fsS "http://localhost:$port/v1/models" > /dev/null 2>&1; do sleep 2; done
  echo "model server on :$port is up"
done
