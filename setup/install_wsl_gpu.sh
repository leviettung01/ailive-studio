#!/usr/bin/env bash
# Cai dat LiveTalking + Ultralight-Digital-Human + VieNeu-TTS trong WSL2 Ubuntu (cho may RTX 3060 12GB)
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
EXT_DIR="$ROOT_DIR/external"
mkdir -p "$EXT_DIR"

echo "============================================================"
echo "  AILive Studio - GPU Stack Installer (Ubuntu / WSL2)"
echo "============================================================"

if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "[LOI] Khong thay nvidia-smi trong WSL2. Hay cai NVIDIA Game Ready Driver moi nhat tren Windows."
  exit 1
fi
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader

echo "[1/5] Cai goi he thong (ffmpeg, git, build-essential, portaudio)..."
sudo apt-get update -y
sudo apt-get install -y git ffmpeg build-essential python3-venv python3-dev libgl1 libglib2.0-0 portaudio19-dev

echo "[2/5] Clone LiveTalking (lipku/LiveTalking)..."
if [[ ! -d "$EXT_DIR/LiveTalking" ]]; then
  git clone --depth 1 https://github.com/lipku/LiveTalking.git "$EXT_DIR/LiveTalking"
else
  echo "  -> Da ton tai $EXT_DIR/LiveTalking, bo qua."
fi

echo "[3/5] Clone Ultralight-Digital-Human (anliyuan/Ultralight-Digital-Human)..."
if [[ ! -d "$EXT_DIR/Ultralight-Digital-Human" ]]; then
  git clone --depth 1 https://github.com/anliyuan/Ultralight-Digital-Human.git "$EXT_DIR/Ultralight-Digital-Human"
else
  echo "  -> Da ton tai $EXT_DIR/Ultralight-Digital-Human, bo qua."
fi

echo "[4/5] Cai moi truong VieNeu-TTS v3 Turbo (port 8020)..."
if [[ ! -d "$ROOT_DIR/services/.venv" ]]; then
  python3 -m venv "$ROOT_DIR/services/.venv"
fi
"$ROOT_DIR/services/.venv/bin/pip" install --upgrade pip
"$ROOT_DIR/services/.venv/bin/pip" install -r "$ROOT_DIR/services/requirements-vieneu.txt"

echo "[5/5] Cai moi truong LiveTalking (PyTorch CUDA 12.1 + requirements)..."
if [[ ! -d "$EXT_DIR/LiveTalking/.venv" ]]; then
  python3 -m venv "$EXT_DIR/LiveTalking/.venv"
fi
LT_PIP="$EXT_DIR/LiveTalking/.venv/bin/pip"
"$LT_PIP" install --upgrade pip
"$LT_PIP" install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
if [[ -f "$EXT_DIR/LiveTalking/requirements.txt" ]]; then
  "$LT_PIP" install -r "$EXT_DIR/LiveTalking/requirements.txt" || echo "[CANH BAO] Mot so goi phu cua LiveTalking can xem them trong INSTALL.md"
fi

echo ""
echo "============================================================"
echo "  [HOAN TAT] Da cai xong stack GPU!"
echo "  Buoc tiep theo:"
echo "  1. Chuan hoa & train avatar 3-5 phut: bash setup/train_ultralight.sh <video.mp4> host_main"
echo "  2. Khoi dong dich vu GPU:             bash setup/run_gpu_services.sh host_main"
echo "============================================================"
