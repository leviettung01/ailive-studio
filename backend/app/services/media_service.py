from __future__ import annotations

import asyncio
import json
import re
import shutil
from pathlib import Path
from typing import Any

from ..config import AUDIO_SCRIPTS_DIR, MEDIA_DIR, MUSIC_DIR, VOICES_DIR


def safe_filename(name: str) -> str:
    base = Path(name).name
    stem = re.sub(r"[^0-9A-Za-zÀ-ỹ._-]", "_", Path(base).stem)[:64]
    ext = re.sub(r"[^0-9A-Za-z.]", "", Path(base).suffix)[:10]
    return f"{stem or 'file'}{ext}"


async def probe_video(path: Path) -> dict[str, Any]:
    size_mb = round(path.stat().st_size / (1024 * 1024), 2)
    info: dict[str, Any] = {
        "filename": path.name,
        "url": f"/media/{path.name}",
        "size_mb": size_mb,
        "width": 0,
        "height": 0,
        "fps": 0.0,
        "duration_sec": 0.0,
        "codec": "",
        "has_audio": False,
        "est_ram_gb": 0.0,
        "ram_level": "ok",  # ok | warn | danger
        "ram_note": "",
        "ready_for_3060": False,
    }
    if not shutil.which("ffprobe"):
        info["ram_note"] = "Thiếu ffprobe để phân tích video."
        return info

    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, _ = await proc.communicate()
    if proc.returncode != 0:
        return info
    data = json.loads(out.decode(errors="ignore") or "{}")
    fmt = data.get("format", {})
    dur = float(fmt.get("duration") or 0.0)
    info["duration_sec"] = round(dur, 1)
    for s in data.get("streams", []):
        if s.get("codec_type") == "video" and not info["width"]:
            info["width"] = int(s.get("width") or 0)
            info["height"] = int(s.get("height") or 0)
            info["codec"] = str(s.get("codec_name") or "")
            fr = str(s.get("r_frame_rate") or "25/1")
            if "/" in fr:
                a, b = fr.split("/", 1)
                info["fps"] = round(float(a) / max(1.0, float(b)), 2)
            else:
                info["fps"] = round(float(fr), 2)
        elif s.get("codec_type") == "audio":
            info["has_audio"] = True

    if info["width"] and info["height"] and dur > 0:
        # Uncompressed RGB24 frames preloaded in RAM by LiveTalking
        fps_eff = 25.0
        est_gb = (info["width"] * info["height"] * 3 * fps_eff * dur) / (1024 ** 3)
        info["est_ram_gb"] = round(est_gb, 1)
        if est_gb > 24.0:
            info["ram_level"] = "danger"
            info["ram_note"] = "Vượt mức an toàn cho 32 GB RAM! Hãy bấm Chuẩn hóa 720×1280 @ 25 FPS (hoặc cắt 3 phút)."
        elif est_gb > 16.0:
            info["ram_level"] = "warn"
            info["ram_note"] = "Khá sát mức 32 GB RAM. Nên để 720×1280 dài 2.5–3.5 phút."
        else:
            info["ram_level"] = "ok"
            info["ram_note"] = "An toàn cho máy 32 GB RAM."
        info["ready_for_3060"] = (
            info["width"] <= 720 and info["height"] <= 1280 and 24.0 <= info["fps"] <= 26.0 and est_gb <= 22.0
        )
    return info


async def list_media() -> list[dict[str, Any]]:
    exts = {".mp4", ".mov", ".mkv", ".webm"}
    files = sorted((p for p in MEDIA_DIR.iterdir() if p.is_file() and p.suffix.lower() in exts), key=lambda p: p.stat().st_mtime, reverse=True)
    return [await probe_video(f) for f in files]


def list_voices() -> list[dict[str, Any]]:
    exts = {".wav", ".mp3", ".flac", ".m4a"}
    files = sorted((p for p in VOICES_DIR.iterdir() if p.is_file() and p.suffix.lower() in exts), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {
            "filename": f.name,
            "url": f"/voices/{f.name}",
            "size_kb": round(f.stat().st_size / 1024, 1),
        }
        for f in files
    ]


def list_music() -> list[dict[str, Any]]:
    exts = {".mp3", ".wav", ".ogg", ".m4a"}
    files = sorted((p for p in MUSIC_DIR.iterdir() if p.is_file() and p.suffix.lower() in exts), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {"filename": f.name, "url": f"/music/{f.name}", "size_mb": round(f.stat().st_size / (1024 * 1024), 2)}
        for f in files
    ]


def list_audio_scripts() -> list[dict[str, Any]]:
    exts = {".wav", ".mp3", ".flac", ".m4a", ".ogg"}
    files = sorted((p for p in AUDIO_SCRIPTS_DIR.iterdir() if p.is_file() and p.suffix.lower() in exts), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {"filename": f.name, "url": f"/audio-scripts/{f.name}", "size_kb": round(f.stat().st_size / 1024, 1)}
        for f in files
    ]


async def convert_video_for_rtx3060(
    filename: str, width: int = 720, height: int = 1280, fps: int = 25
) -> dict[str, Any]:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("Không tìm thấy FFmpeg trong hệ thống.")
    src = MEDIA_DIR / Path(filename).name
    if not src.exists():
        raise FileNotFoundError(f"Không tìm thấy video: {filename}")
    out_name = f"{src.stem}_{width}x{height}_{fps}fps.mp4"
    dst = MEDIA_DIR / out_name
    vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps}"
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src), "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ar", "44100", "-b:a", "128k",
        "-movflags", "+faststart", str(dst),
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg convert lỗi: {err.decode(errors='ignore')[:250]}")
    return await probe_video(dst)


async def extract_voice_sample(filename: str, start_sec: float = 5.0, duration_sec: float = 6.0) -> dict[str, Any]:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("Không tìm thấy FFmpeg trong hệ thống.")
    src = MEDIA_DIR / Path(filename).name
    if not src.exists():
        raise FileNotFoundError(f"Không tìm thấy video: {filename}")
    duration_sec = max(3.0, min(15.0, float(duration_sec)))
    start_sec = max(0.0, float(start_sec))
    out_name = f"voice_{src.stem}_{int(start_sec)}s.wav"
    dst = VOICES_DIR / out_name
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", str(start_sec), "-t", str(duration_sec), "-i", str(src),
        "-vn", "-ac", "1", "-ar", "24000",
        "-af", "highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11",
        "-c:a", "pcm_s16le", str(dst),
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg tách giọng lỗi: {err.decode(errors='ignore')[:250]}")
    return {
        "filename": out_name,
        "url": f"/voices/{out_name}",
        "size_kb": round(dst.stat().st_size / 1024, 1),
        "duration_sec": duration_sec,
    }
