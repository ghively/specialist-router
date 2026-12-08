#!/usr/bin/env bash
# Download the exact small-model files used in results/real-cpu, from Docker Hub's ai/ namespace,
# without Docker. Each file is checked against the sha256 the run used.
# Usage: scripts/pull_gguf_dockerhub.sh [models_dir]
set -euo pipefail
dir=${1:-models}
mkdir -p "$dir"
pull() {  # repo tag out expected_sha256
  local repo=$1 tag=$2 out=$dir/$3 want=$4 token digest
  token=$(curl -fsS "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$repo:pull" \
          | python3 -c "import json,sys;print(json.load(sys.stdin)['token'])")
  digest=$(curl -fsS -H "Authorization: Bearer $token" -H "Accept: application/vnd.oci.image.manifest.v1+json" \
           "https://registry-1.docker.io/v2/$repo/manifests/$tag" \
           | python3 -c "import json,sys;m=json.load(sys.stdin);print([l['digest'] for l in m['layers'] if 'gguf' in l['mediaType']][0])")
  if [ "${digest#sha256:}" != "$want" ]; then
    echo "warning: $repo:$tag now points at ${digest#sha256:}, the run used $want" >&2
  fi
  curl -fL -C - -H "Authorization: Bearer $token" -o "$out" "https://registry-1.docker.io/v2/$repo/blobs/sha256:$want"
  echo "$want  $out" | sha256sum -c -
}
pull ai/qwen2.5  3B-Q4_K_M qwen2.5-3b-q4km.gguf  48f4925de3417c3e259c5b460024ec9907458c52c9a7aab81269a4befd473e5e
pull ai/llama3.2 3B-Q4_K_M llama3.2-3b-q4km.gguf 91651317fc958f8e6b4f1414cd71e2529ad335b4a6af9c3add2f5f09c822fba0
