#!/usr/bin/env bash
# Start llama-server with the locally cached Qwen4 GGUF.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] && set -a && . ./.env && set +a

SNAP=$(ls -d "$HOME"/.cache/huggingface/hub/models--unsloth--Qwen4-35B-A3B-GGUF/snapshots/* | head -1)
MODEL="${LLAMA_GGUF:-$SNAP/UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf}"

exec llama-server \
  -m "$MODEL" \
  --alias "${LLAMA_MODEL:-qwen4}" \
  --host 127.0.0.1 --port "${LLAMA_PORT:-8080}" \
  -c "${LLAMA_CTX:-32768}" \
  -ngl 99 --flash-attn on --jinja \
  --reasoning-budget "${LLAMA_REASONING_BUDGET:-2048}"
