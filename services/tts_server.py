"""
VieNeu-TTS v3 Turbo local microservice for AILive Studio.
Chay tren may RTX 3060 (GPU) hoac CPU (ONNX INT8, RTF ~0.35, 0 GB VRAM).

Cach chay:
    pip install -r services/requirements-vieneu.txt
    uvicorn services.tts_server:app --host 0.0.0.0 --port 8020
"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

PRECISION = os.getenv("VIENEU_PRECISION", "int8")  # int8 | fp32 (ONNX CPU)
DEVICE = os.getenv("VIENEU_DEVICE", "cpu")  # cpu | cuda

app = FastAPI(title="VieNeu-TTS Local Service", version="1.0.0")
_engine = None


def get_engine():
    global _engine
    if _engine is None:
        try:
            from vieneu import Vieneu
        except ImportError as e:
            raise RuntimeError("Chưa cài `vieneu`. Chạy: pip install -r services/requirements-vieneu.txt") from e
        try:
            _engine = Vieneu(precision=PRECISION)
        except TypeError:
            _engine = Vieneu()
    return _engine


@app.get("/health")
def health():
    return {"ok": True, "precision": PRECISION, "device": DEVICE, "loaded": _engine is not None}


@app.post("/v1/tts")
async def synthesize(
    text: str = Form(...),
    ref_text: str = Form(""),
    denoise: str = Form("true"),
    voice_id: str = Form(""),
    ref_audio: Optional[UploadFile] = File(None),
):
    if not text.strip():
        raise HTTPException(400, "Thiếu nội dung text.")
    try:
        eng = get_engine()
    except Exception as e:
        raise HTTPException(500, str(e)) from e

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory() as td:
        tmp_dir = Path(td)
        out_wav = tmp_dir / "out.wav"
        ref_path: Optional[Path] = None
        if ref_audio is not None:
            ref_path = tmp_dir / (ref_audio.filename or "ref.wav")
            ref_path.write_bytes(await ref_audio.read())

        kwargs = {"denoise": denoise.lower() == "true"}
        if ref_path:
            kwargs["ref_audio"] = str(ref_path)
            if ref_text.strip():
                kwargs["ref_text"] = ref_text.strip()
        elif voice_id.strip():
            kwargs["voice_id"] = voice_id.strip()

        try:
            audio = eng.infer(text.strip(), **kwargs)
        except TypeError:
            kwargs.pop("voice_id", None)
            audio = eng.infer(text.strip(), **kwargs)
        eng.save(audio, str(out_wav))
        data = out_wav.read_bytes()

    ms = round((time.perf_counter() - t0) * 1000, 1)
    return Response(content=data, media_type="audio/wav", headers={"X-Latency-Ms": str(ms)})
