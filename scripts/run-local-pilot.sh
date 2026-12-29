#!/usr/bin/env bash
# Run one model at a time on CPU; weights and runtime must already be downloaded.
set -euo pipefail
cd "$(dirname "$0")/.."

: "${LLAMA_SERVER:?Set LLAMA_SERVER to official llama-server executable}"
: "${SPARK_17_GGUF:?Set SPARK_17_GGUF to the official 1.7B GGUF file}"
: "${SPARK_4_GGUF:?Set SPARK_4_GGUF to the official 4B GGUF file}"
SKILL_DIR="${SKILL_DIR:-.installed-skills/evidence/completion-evidence-check}"
OUT="${OUT:-runs/local-pilot-$(date +%Y%m%d-%H%M%S)}"
PORT="${PORT:-18080}"
THREADS="${THREADS:-8}"
TASK_ID="${TASK_ID:-office-ledger-a}"
MAX_TURNS="${MAX_TURNS:-8}"
MAX_TOKENS="${MAX_TOKENS:-256}"
PROTOCOL="${PROTOCOL:-json}"
mkdir -p "$OUT"
runtime_version="$("$LLAMA_SERVER" --version 2>&1 | tr '\n' ' ')"
server_pid=""
finish() {
  if [[ -n "$server_pid" ]] && kill -0 "$server_pid" 2>/dev/null; then
    kill "$server_pid"; wait "$server_pid" || true
  fi
  server_pid=""
}
trap finish EXIT INT TERM
run_model() {
  local label="$1" file="$2" id="$3" rev="$4" expected_sha="$5" sha
  sha="$(sha256sum "$file" | cut -d' ' -f1)"
  [[ "$sha" == "$expected_sha" ]] || { echo "Model checksum mismatch for $label" >&2; return 1; }
  printf '%s\t%s\t%s\t%s\n' "$label" "$rev" "$sha" "$runtime_version" >> "$OUT/checkpoints.tsv"
  "$LLAMA_SERVER" -m "$file" --alias "$id" --host 127.0.0.1 --port "$PORT" \
    -c 8192 -t "$THREADS" -np 1 -ngl 0 --reasoning off >"$OUT/server-$label.log" 2>&1 &
  server_pid=$!
  for i in $(seq 1 120); do
    if curl --noproxy '*' -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then break; fi
    if ! kill -0 "$server_pid" 2>/dev/null; then
      echo "server failed; inspect $OUT/server-$label.log" >&2; return 1
    fi
    sleep 1
  done
  curl --noproxy '*' -fsS "http://127.0.0.1:$PORT/v1/models" > "$OUT/models-$label.json"
  env -u SPARK_API_KEY NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1 \
    python workspace2bench.py eval --backend openai --endpoint "http://127.0.0.1:$PORT/v1" \
      --only-model "$label" --task-id "$TASK_ID" --tasks tasks \
      --model-1-7b XHToken/Spark-X2.6-1.7B --model-4b XHToken/Spark-X2.6-4B \
      --revision-1-7b "$rev file-sha256=$sha runtime=$runtime_version; ctx=8192 threads=$THREADS reasoning=off" \
      --revision-4b "$rev file-sha256=$sha runtime=$runtime_version; ctx=8192 threads=$THREADS reasoning=off" \
      --skill "$SKILL_DIR" --skill-lock skillhub.lock.json --seed 42 \
      --protocol "$PROTOCOL" --max-turns "$MAX_TURNS" --max-tokens "$MAX_TOKENS" --out "$OUT/$label"
  finish
}
run_model "1.7B" "$SPARK_17_GGUF" "XHToken/Spark-X2.6-1.7B" "XHToken/Spark-X2.6-1.7B-GGUF@547ea7e236a6021ff027eab8e393f1bc38b6de81 Q4_K_M" "7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7"
run_model "4B" "$SPARK_4_GGUF" "XHToken/Spark-X2.6-4B" "XHToken/Spark-X2.6-4B-GGUF@0a9d1b456a1d36262a7f2bf2196ca9458ce5b314 Q4_K_M" "91cb2811aebb47ac916aa619d27d4cdd7f4143106b7917accb8ead4cd7f5cbd9"
python - "$OUT" <<'PY'
import json, sys
from pathlib import Path
p=Path(sys.argv[1]); a=json.loads((p/"1.7B/summary.json").read_text()); b=json.loads((p/"4B/summary.json").read_text())
out={"backend":"openai","scope":"single selected synthetic task; not a generalization benchmark","all_replay_verified":a["all_replay_verified"] and b["all_replay_verified"],"groups":a["groups"]+b["groups"]}
(p/"summary.json").write_text(json.dumps(out,indent=2)+"\n")
print(json.dumps(out,indent=2))
PY
