from __future__ import annotations

import asyncio
import hashlib
import shutil
import time
import wave
from pathlib import Path
from typing import Any

import httpx

from ..config import AUDIO_SCRIPTS_DIR, CACHE_DIR, VOICES_DIR
from .text_pipeline import estimate_speech_seconds


def _has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def _wav_duration(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return round(frames / float(rate), 2) if rate else 0.0
    except Exception:
        return 0.0


def _write_silent_wav(path: Path, duration_sec: float, sample_rate: int = 24000) -> None:
    nframes = max(1, int(duration_sec * sample_rate))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * nframes)


async def _postprocess_audio(
    src_path: Path,
    dst_wav: Path,
    fade_ms: int = 12,
    normalize_enabled: bool = True,
    target_lufs: float = -14.0,
) -> float:
    """Convert to clean 24kHz 16-bit mono WAV, apply fade-in/out to prevent clicks, and optionally normalize."""
    if not _has_ffmpeg():
        if src_path.suffix.lower() == ".wav":
            shutil.copyfile(src_path, dst_wav)
            return _wav_duration(dst_wav)
        raise RuntimeError("Cần cài FFmpeg để chuyển đổi và chuẩn hóa âm thanh.")

    # Probe duration first for accurate fade-out start
    probe_cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(src_path),
    ]
    proc = await asyncio.create_subprocess_exec(
        *probe_cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, _ = await proc.communicate()
    try:
        dur = max(0.2, float(out.decode().strip()))
    except Exception:
        dur = 3.0

    fade_s = max(0.0, min(0.08, fade_ms / 1000.0))
    filters: list[str] = []
    if normalize_enabled:
        filters.append(f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11")
    if fade_s > 0 and dur > fade_s * 3:
        fade_out_st = max(0.0, dur - fade_s)
        filters.append(f"afade=t=in:st=0:d={fade_s:.3f}")
        filters.append(f"afade=t=out:st={fade_out_st:.3f}:d={fade_s:.3f}")

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src_path)]
    if filters:
        cmd += ["-af", ",".join(filters)]
    cmd += ["-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(dst_wav)]

    proc2 = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    _, err = await proc2.communicate()
    if proc2.returncode != 0:
        raise RuntimeError(f"FFmpeg xử lý audio lỗi: {err.decode(errors='ignore')[:200]}")
    return _wav_duration(dst_wav) or dur


async def synthesize_speech(
    text: str,
    settings: dict[str, Any],
    engine_override: str | None = None,
    voice_override: str | None = None,
    ref_audio_override: str | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    Returns dict: {
        audio_path: Path, filename: str, url: str,
        duration_sec: float, latency_ms: float, cached: bool, engine: str, rtf: float
    }
    """
    engine = (engine_override or settings.get("tts_engine") or "mock").strip()
    voice = (voice_override or settings.get("tts_voice") or "vi-VN-HoaiMyNeural").strip()
    rate = (settings.get("tts_rate") or "+0%").strip()
    ref_audio = (ref_audio_override if ref_audio_override is not None else settings.get("tts_ref_audio") or "").strip()
    fade_ms = int(settings.get("audio_fade_ms") or 12)
    norm_on = bool(settings.get("audio_normalize_enabled", True))
    lufs = float(settings.get("audio_normalize_lufs") or -14.0)

    cache_key = hashlib.sha256(
        f"{engine}|{voice}|{rate}|{ref_audio}|{fade_ms}|{norm_on}|{lufs}|{text}".encode("utf-8")
    ).hexdigest()[:24]
    out_name = f"tts_{cache_key}.wav"
    out_path = CACHE_DIR / out_name

    if use_cache and out_path.exists() and out_path.stat().st_size > 100:
        dur = _wav_duration(out_path) or estimate_speech_seconds(text)
        return {
            "audio_path": out_path,
            "filename": out_name,
            "url": f"/audio-cache/{out_name}",
            "duration_sec": dur,
            "latency_ms": 1.0,
            "cached": True,
            "engine": engine,
            "rtf": 0.0,
        }

    t0 = time.perf_counter()
    raw_tmp = CACHE_DIR / f"tmp_{cache_key}.bin"
    try:
        if engine == "mock":
            est = estimate_speech_seconds(text)
            _write_silent_wav(out_path, est)
            dur = est
        elif engine == "edge_tts":
            import edge_tts

            raw_mp3 = CACHE_DIR / f"tmp_{cache_key}.mp3"
            comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
            await comm.save(str(raw_mp3))
            dur = await _postprocess_audio(raw_mp3, out_path, fade_ms, norm_on, lufs)
            raw_mp3.unlink(missing_ok=True)
        elif engine == "vieneu_http":
            tts_url = (settings.get("tts_url") or "http://127.0.0.1:8020").rstrip("/")
            payload: dict[str, Any] = {
                "text": text,
                "denoise": str(bool(settings.get("tts_denoise", True))).lower(),
                "ref_text": settings.get("tts_ref_text") or "",
                "voice_id": voice,
            }
            files = None
            ref_file = VOICES_DIR / Path(ref_audio).name if ref_audio else None
            if ref_file and ref_file.exists():
                files = {"ref_audio": (ref_file.name, ref_file.read_bytes(), "audio/wav")}
            async with httpx.AsyncClient(timeout=30.0) as client:
                if files:
                    resp = await client.post(f"{tts_url}/v1/tts", data=payload, files=files)
                else:
                    resp = await client.post(f"{tts_url}/v1/tts", data=payload)
                resp.raise_for_status()
                raw_wav = CACHE_DIR / f"tmp_{cache_key}.wav"
                raw_wav.write_bytes(resp.content)
            dur = await _postprocess_audio(raw_wav, out_path, fade_ms, norm_on, lufs)
            raw_wav.unlink(missing_ok=True)
        elif engine == "openai_compat":
            tts_url = (settings.get("tts_url") or "http://127.0.0.1:8020").rstrip("/")
            headers = {"Content-Type": "application/json"}
            if settings.get("tts_api_key"):
                headers["Authorization"] = f"Bearer {settings['tts_api_key']}"
            body = {"model": "tts-1", "input": text, "voice": voice, "response_format": "wav"}
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(f"{tts_url}/v1/audio/speech", headers=headers, json=body)
                resp.raise_for_status()
                raw_wav = CACHE_DIR / f"tmp_{cache_key}.wav"
                raw_wav.write_bytes(resp.content)
            dur = await _postprocess_audio(raw_wav, out_path, fade_ms, norm_on, lufs)
            raw_wav.unlink(missing_ok=True)
        else:
            raise RuntimeError(f"TTS engine không hỗ trợ: {engine}")
    finally:
        raw_tmp.unlink(missing_ok=True)

    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    rtf = round((latency_ms / 1000.0) / max(0.2, dur), 3)
    return {
        "audio_path": out_path,
        "filename": out_name,
        "url": f"/audio-cache/{out_name}",
        "duration_sec": round(dur, 2),
        "latency_ms": latency_ms,
        "cached": False,
        "engine": engine,
        "rtf": rtf,
    }


def cleanup_audio_cache(max_files: int = 250) -> int:
    files = sorted(CACHE_DIR.glob("tts_*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed = 0
    for f in files[max_files:]:
        try:
            f.unlink()
            removed += 1
        except OSError:
            pass
    return removed


async def prepare_script_audio(filename: str, settings: dict[str, Any], use_cache: bool = True) -> dict[str, Any]:
    """Normalize a real recorded human audio script file (.wav/.mp3) to 24kHz mono WAV with fade & LUFS."""
    src = AUDIO_SCRIPTS_DIR / Path(filename).name
    if not src.is_file():
        raise FileNotFoundError(f"Không tìm thấy file audio kịch bản: {filename}")
    fade_ms = int(settings.get("audio_fade_ms") or 12)
    norm_on = bool(settings.get("audio_normalize_enabled", True))
    lufs = float(settings.get("audio_normalize_lufs") or -14.0)
    st = src.stat()
    key = hashlib.sha256(f"real|{src.name}|{st.st_size}|{st.st_mtime_ns}|{fade_ms}|{norm_on}|{lufs}".encode()).hexdigest()[:20]
    out_name = f"real_{key}.wav"
    out_path = CACHE_DIR / out_name
    if use_cache and out_path.exists() and out_path.stat().st_size > 100:
        dur = _wav_duration(out_path)
        if dur > 0:
            return {
                "audio_path": out_path,
                "filename": out_name,
                "url": f"/audio-cache/{out_name}",
                "duration_sec": round(dur, 2),
                "latency_ms": 1.0,
                "cached": True,
                "engine": "human_audio",
                "rtf": 0.0,
            }
    t0 = time.perf_counter()
    dur = await _postprocess_audio(src, out_path, fade_ms, norm_on, lufs)
    ms = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "audio_path": out_path,
        "filename": out_name,
        "url": f"/audio-cache/{out_name}",
        "duration_sec": round(dur, 2),
        "latency_ms": ms,
        "cached": False,
        "engine": "human_audio",
        "rtf": round((ms / 1000.0) / max(0.2, dur), 3),
    }
