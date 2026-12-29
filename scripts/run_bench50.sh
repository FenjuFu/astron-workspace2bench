#!/usr/bin/env bash
# Reproduce the primary snapshot benchmark with verified GGUF files.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${LLAMA_SERVER:?set LLAMA_SERVER to llama-server from llama.cpp b13799}"
: "${SPARK_17B_GGUF:?provide the pinned 1.7B GGUF path}"
: "${SPARK_4B_GGUF:?provide the pinned 4B GGUF path}"
printf '%s  %s\n' 7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7 "$SPARK_17B_GGUF" 91cb2811aebb47ac916aa619d27d4cdd7f4143106b7917accb8ead4cd7f5cbd9 "$SPARK_4B_GGUF" | sha256sum -c
python bench50.py build
mkdir -p runs/bench50
for model in 1.7B 4B; do
  if [ "$model" = 1.7B ]; then file="$SPARK_17B_GGUF"; else file="$SPARK_4B_GGUF"; fi
  "$LLAMA_SERVER" -m "$file" --alias "XHToken/Spark-X2.6-$model" --host 127.0.0.1 --port 18080 -c 8192 -t 8 -np 4 -ngl 0 --reasoning off >"runs/bench50/server-$model.log" 2>&1 &
  pid=$!
  trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
  ready=0
  for _ in $(seq 1 90); do
    if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:18080/health >/dev/null 2>&1; then ready=1; break; fi
    sleep 1
  done
  test "$ready" = 1
  NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1 python -u bench50.py eval --model "$model" --workers 4
  kill "$pid"; wait "$pid" || true; trap - EXIT
done
python bench50.py report
python verify_evidence.py
