#!/usr/bin/env bash
# Rerun the committed real run (results/real-cpu) and check you get the same results.
#
#   scripts/rerun_real.sh replay   No models needed. Replays every small-model answer from the committed
#                                  caches and every large-model answer from results/real-cpu/stand-in.
#                                  Proves the numbers follow from the committed answers. Must match exactly:
#                                  any difference is an error (exit code 1). Install the exact package
#                                  versions first: pip install -e . -c constraints-real-run.txt
#   scripts/rerun_real.sh live     Calls your own small-model servers (scripts/serve_small_models.sh) with
#                                  empty caches, same models, settings and 300 changes. Large-model answers
#                                  are still replayed from the committed ones. Differences are printed but
#                                  are not an error: timing always moves, and answers can if your
#                                  CPU or llama.cpp build differs; any large-model prompt the committed
#                                  answers do not cover is listed in results/rerun-live/pending.jsonl.
set -euo pipefail
how=${1:-replay}
case $how in
  replay) out=results/rerun-replay; cfg=config/local-cpu.yaml ;;
  live)   out=results/rerun-live; mkdir -p "$out"; cfg=$out/config.yaml
          sed -e "s#results/real-cpu/cache/#$out/cache/#" -e "s#results/real-cpu/stand-in/pending.jsonl#$out/pending.jsonl#" \
              config/local-cpu.yaml > "$cfg" ;;
  *) echo "usage: $0 replay|live" >&2; exit 2 ;;
esac
mkdir -p "$out"
smchain bench --config "$cfg" --data data --limit 300 --no-sweep --out "$out" --trace "$out/trace.jsonl" > "$out/bench.log"
same=0
python scripts/compare_metrics.py results/real-cpu/metrics.json "$out/metrics.json" || same=$?
if [ -s "$out/pending.jsonl" ] || [ -s results/real-cpu/stand-in/pending.jsonl ]; then
  echo "some large-model prompts have no committed answer; see the pending file"
fi
echo "full report: $out/report.md, every model call: $out/trace.jsonl"
if [ "$how" = replay ] && [ "$same" -ne 0 ]; then
  echo "the replay does not match results/real-cpu/metrics.json" >&2
  exit 1
fi
