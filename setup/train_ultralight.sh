#!/usr/bin/env bash
# Chuan hoa video 3-5 phut -> 720x1280 @ 25 FPS va chuan bi / train Ultralight-Digital-Human
# Su dung: bash setup/train_ultralight.sh data/media/host.mp4 host_main
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Cach dung: bash setup/train_ultralight.sh <duong_dan_video.mp4> [avatar_id]"
  exit 1
fi

INPUT_VIDEO="$1"
AVATAR_ID="${2:-host_main}"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
UL_DIR="$ROOT_DIR/external/Ultralight-Digital-Human"
WORK_DIR="$ROOT_DIR/data/avatar_work/$AVATAR_ID"
mkdir -p "$WORK_DIR"

if [[ ! -f "$INPUT_VIDEO" ]]; then
  echo "[LOI] Khong tim thay file: $INPUT_VIDEO"
  exit 1
fi

NORM_VIDEO="$WORK_DIR/${AVATAR_ID}_720x1280_25fps.mp4"
echo "[1/3] Chuan hoa video sang 720x1280 @ 25 FPS (an toan cho 32 GB RAM)..."
ffmpeg -y -hide_banner -loglevel warning -i "$INPUT_VIDEO" \
  -vf "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,fps=25" \
  -c:v libx264 -preset fast -crf 20 -pix_fmt yuv420p \
  -c:a aac -ar 44100 -b:a 128k "$NORM_VIDEO"

DUR=$(ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$NORM_VIDEO")
EST_RAM=$(python3 -c "print(round(720*1280*3*25*float('$DUR')/(1024**3), 1))")
echo "  -> Thoi luong: ${DUR}s | Uoc tinh RAM LiveTalking: ${EST_RAM} GB / 32 GB"
python3 -c "import sys; sys.exit(0 if float('$EST_RAM') <= 24 else 1)" || \
  echo "  [CANH BAO] RAM uoc tinh > 24 GB! Nen cat video con 150-210 giay (2.5-3.5 phut)."

echo "[2/3] Tach mau giong 6 giay cho VieNeu-TTS..."
VOICE_WAV="$ROOT_DIR/data/voices/voice_${AVATAR_ID}.wav"
ffmpeg -y -hide_banner -loglevel warning -ss 5 -t 6 -i "$NORM_VIDEO" \
  -vn -ac 1 -ar 24000 -af "highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11" \
  -c:a pcm_s16le "$VOICE_WAV"
echo "  -> Da luu mau giong: $VOICE_WAV"

echo "[3/3] Huong dan chay train Ultralight-Digital-Human:"
cat <<EOF
------------------------------------------------------------
Video chuan hoa: $NORM_VIDEO
Chay cac buoc sau trong $UL_DIR (dung venv LiveTalking):

  cd "$UL_DIR"
  source "$ROOT_DIR/external/LiveTalking/.venv/bin/activate"
  # 1. Tach du lieu mat + audio (tham khao README Ultralight cho tham so --asr hubert hoac wenet)
  python data_utils/process.py "$NORM_VIDEO" --asr hubert

  # 2. Train checkpoint rieng (~15-45 phut tren RTX 3060 12GB)
  python train.py --dataset_dir "$WORK_DIR" --save_dir "$WORK_DIR/checkpoint" --asr hubert --epochs 200

  # 3. Copy thu muc avatar (full_imgs, face_imgs, coords.pkl, checkpoint) vao:
  #    $ROOT_DIR/external/LiveTalking/data/avatars/$AVATAR_ID
  #    (Xem them: https://livetalking-doc.readthedocs.io/ - muc Ultralight)
------------------------------------------------------------
EOF
