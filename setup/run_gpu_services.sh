#!/usr/bin/env bash
# Khoi dong dong thoi VieNeu-TTS (CPU ONNX INT8, port 8020) va LiveTalking (GPU, port 8010)
# Su dung: bash setup/run_gpu_services.sh [avatar_id] [model]
set -euo pipefail

AVATAR_ID="${1:-host_main}"
MODEL="${2:-ultralight}" # ultralight | wav2lip | musetalk
BATCH_SIZE="${3:-8}"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
LT_DIR="$ROOT_DIR/external/LiveTalking"

cleanup() {
  echo ""
  echo "[INFO] Dang dung cac dich vu GPU..."
  kill "${TTS_PID:-}" "${LT_PID:-}" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[1/2] Khoi dong VieNeu-TTS v3 Turbo (port 8020, ONNX INT8 tren CPU de giu 100% VRAM cho lip-sync)..."
(
  cd "$ROOT_DIR"
  VIENEU_PRECISION=int8 VIENEU_DEVICE=cpu \
    "$ROOT_DIR/services/.venv/bin/uvicorn" services.tts_server:app --host 0.0.0.0 --port 8020
) &
TTS_PID=$!

sleep 2

echo "[2/2] Khoi dong LiveTalking (port 8010, model=$MODEL, avatar=$AVATAR_ID, batch=$BATCH_SIZE)..."
(
  cd "$LT_DIR"
  "$LT_DIR/.venv/bin/python" app.py \
    --transport webrtc \
    --model "$MODEL" \
    --avatar_id "$AVATAR_ID" \
    --batch_size "$BATCH_SIZE" \
    --listenport 8010
) &
LT_PID=$!

echo "[OK] VieNeu-TTS:  http://127.0.0.1:8020/health"
echo "[OK] LiveTalking: http://127.0.0.1:8010"
echo "Nhan Ctrl+C de dung ca 2 dich vu."
wait
