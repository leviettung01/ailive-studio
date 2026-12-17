from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import (
    AUDIO_SCRIPTS_DIR,
    CACHE_DIR,
    FRONTEND_DIST,
    LLM_PRESETS,
    LOGS_DIR,
    MEDIA_DIR,
    MUSIC_DIR,
    VOICES_DIR,
)
from .database import Database
from .models import (
    AnnouncementIn,
    BannedWordIn,
    BlockedUserIn,
    ChunkDoneRequest,
    ConvertMediaRequest,
    CountdownAction,
    ExtractVoiceRequest,
    FaqIn,
    GenerateScriptsRequest,
    ImportSnapshotRequest,
    KbDocIn,
    KbSearchRequest,
    LiveTalkingActionRequest,
    LiveTalkingOfferRequest,
    LiveTalkingRecordRequest,
    LiveTalkingSessionRequest,
    ManualReplyRequest,
    ModerateCommentRequest,
    ObsConnectRequest,
    ObsSceneSwitchRequest,
    ObsSetupSceneRequest,
    ObsSourceToggleRequest,
    ObsToggleRequest,
    OverlayPatch,
    PersonaIn,
    ProductIn,
    PronunciationIn,
    ScriptBlockIn,
    SettingsPatch,
    SimulateCommentRequest,
    SpeakNowRequest,
    TestPipelineRequest,
    TestTextGuardRequest,
    TiktokConnectRequest,
    TtsTestRequest,
)
from .services.live_engine import LiveEngine
from .services.llm_client import (
    generate_offline_script_blocks,
    generate_script_blocks,
    test_llm_connection,
)
from .services.media_service import (
    convert_video_for_rtx3060,
    extract_voice_sample,
    list_audio_scripts,
    list_media,
    list_music,
    list_voices,
    probe_video,
    safe_filename,
)
from .services.scope_guard import search_kb
from .services.system_info import get_system_health
from .services.text_pipeline import (
    apply_banned_words,
    normalize_for_tts,
    split_into_sentence_chunks,
)
from .services.tts_service import cleanup_audio_cache, synthesize_speech

from .services.mcp_bridge import router as mcp_router, studio_server

db = Database()
engine = LiveEngine(db)
async def mcp_app(scope, receive, send):
    await app.state.mcp_http(scope, receive, send)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.add_log("INFO", "SYSTEM", "AILive Studio backend đã khởi động.")
    mcp_server = studio_server(engine)
    _.state.mcp_http = mcp_server.streamable_http_app()
    async with mcp_server.session_manager.run():
        yield
    await engine.stop()
    await engine.tiktok.disconnect()
    await engine.obs.disconnect()


app = FastAPI(title="AILive Studio API", version="1.0.0", lifespan=lifespan)

app.include_router(mcp_router)
app.mount("/mcp", mcp_app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")
app.mount("/voices", StaticFiles(directory=str(VOICES_DIR)), name="voices")
app.mount("/music", StaticFiles(directory=str(MUSIC_DIR)), name="music")
app.mount("/audio-scripts", StaticFiles(directory=str(AUDIO_SCRIPTS_DIR)), name="audio-scripts")
app.mount("/audio-cache", StaticFiles(directory=str(CACHE_DIR)), name="audio-cache")


# --- WebSocket ---
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await engine.register_ws(ws)
    try:
        while True:
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_text('{"type":"pong"}')
    except WebSocketDisconnect:
        engine.unregister_ws(ws)
    except Exception:
        engine.unregister_ws(ws)


# --- Health & Bootstrap ---
@app.get("/api/health")
def api_health() -> dict[str, Any]:
    return {"ok": True, "system": get_system_health(), "state": engine.state}


@app.get("/api/bootstrap")
def api_bootstrap() -> dict[str, Any]:
    return {
        "state": engine.snapshot(),
        "settings": db.get_settings(),
        "llm_presets": LLM_PRESETS,
        "products": db.list_products(),
        "faqs": db.list_faqs(),
        "pronunciations": db.list_pronunciations(),
        "banned_words": db.list_banned_words(),
        "personas": db.list_personas(),
        "announcements": db.list_announcements(),
        "kb_docs": db.list_kb_docs(),
        "blocked_users": db.list_blocked_users(),
        "comments": engine.comment_feed[:80],
        "logs": db.list_logs(100),
        "system": get_system_health(),
    }


# --- Settings & Overlay ---
@app.get("/api/settings")
def api_get_settings() -> dict[str, Any]:
    return db.get_settings()


@app.patch("/api/settings")
async def api_patch_settings(body: SettingsPatch) -> dict[str, Any]:
    updated = db.update_settings(body.values)
    engine.livetalking.api_key = str(updated.get("livetalking_api_key") or "")
    await engine.broadcast_state()
    return updated


@app.patch("/api/overlay")
async def api_patch_overlay(body: OverlayPatch) -> dict[str, Any]:
    updated = db.update_settings({"overlay": body.values})
    await engine.broadcast("overlay", updated["overlay"])
    await engine.broadcast_state()
    return updated["overlay"]


@app.post("/api/overlay/countdown")
async def api_countdown(body: CountdownAction) -> dict[str, Any]:
    ov = db.get_settings()["overlay"]
    now = time.time()
    if body.action == "set" and body.seconds is not None:
        ov["countdown_seconds"] = max(10, int(body.seconds))
        ov["countdown_running"] = False
        ov["countdown_ends_at"] = 0.0
    elif body.action == "start":
        secs = int(body.seconds if body.seconds is not None else ov.get("countdown_seconds") or 900)
        ov["countdown_seconds"] = max(10, secs)
        ov["countdown_running"] = True
        ov["countdown_ends_at"] = now + ov["countdown_seconds"]
    elif body.action == "pause":
        if ov.get("countdown_running") and ov.get("countdown_ends_at"):
            ov["countdown_seconds"] = max(0, int(ov["countdown_ends_at"] - now))
        ov["countdown_running"] = False
        ov["countdown_ends_at"] = 0.0
    elif body.action == "reset":
        ov["countdown_seconds"] = int(body.seconds if body.seconds is not None else 900)
        ov["countdown_running"] = False
        ov["countdown_ends_at"] = 0.0
    updated = db.update_settings({"overlay": ov})
    await engine.broadcast("overlay", updated["overlay"])
    await engine.broadcast_state()
    return updated["overlay"]


# --- Engine Controls ---
@app.get("/api/engine/state")
def api_engine_state() -> dict[str, Any]:
    return engine.snapshot()


@app.post("/api/engine/start")
async def api_engine_start() -> dict[str, Any]:
    return await engine.start()


@app.post("/api/engine/pause")
async def api_engine_pause() -> dict[str, Any]:
    return await engine.pause()


@app.post("/api/engine/stop")
async def api_engine_stop() -> dict[str, Any]:
    return await engine.stop()


@app.post("/api/engine/skip")
async def api_engine_skip() -> dict[str, Any]:
    await engine.skip_current()
    return {"ok": True}


@app.post("/api/engine/speak")
async def api_engine_speak(body: SpeakNowRequest) -> dict[str, Any]:
    items = await engine.speak_now(body.text, priority=body.priority, interrupt=body.interrupt, label=body.label)
    if not items:
        raise HTTPException(400, "Câu bị chặn bởi bộ lọc từ cấm hoặc rỗng.")
    return {"ok": True, "items": items}


@app.post("/api/engine/chunk-done")
def api_chunk_done(body: ChunkDoneRequest) -> dict[str, Any]:
    engine.notify_chunk_done(body.item_id)
    return {"ok": True}


@app.delete("/api/engine/queue/{item_id}")
async def api_delete_queue_item(item_id: str) -> dict[str, Any]:
    ok = engine.remove_queue_item(item_id)
    await engine.broadcast_state()
    return {"ok": ok}


@app.post("/api/engine/reload-scripts")
async def api_reload_scripts() -> dict[str, Any]:
    engine.clear_script_queue()
    engine._refill_script_queue(force_reset=True)
    await engine.broadcast_state()
    return engine.snapshot()


# --- Products ---
@app.get("/api/products")
def api_list_products() -> list[dict[str, Any]]:
    return db.list_products()


@app.post("/api/products")
async def api_create_product(body: ProductIn) -> dict[str, Any]:
    p = db.create_product(body.model_dump())
    await engine.broadcast_state()
    return p


@app.put("/api/products/{pid}")
async def api_update_product(pid: int, body: ProductIn) -> dict[str, Any]:
    p = db.update_product(pid, body.model_dump())
    if not p:
        raise HTTPException(404, "Không tìm thấy sản phẩm.")
    await engine.broadcast_state()
    return p


@app.post("/api/products/{pid}/pin")
async def api_pin_product(pid: int) -> dict[str, Any]:
    p = db.pin_product(pid)
    if not p:
        raise HTTPException(404, "Không tìm thấy sản phẩm.")
    engine._refill_script_queue(force_reset=True)
    await engine.log("INFO", "PRODUCT", f"Đã ghim sản phẩm #{p['cart_index']}: {p['short_name'] or p['name']}")
    await engine.broadcast_state()
    return p


@app.delete("/api/products/{pid}")
async def api_delete_product(pid: int) -> dict[str, Any]:
    if not db.delete_product(pid):
        raise HTTPException(404, "Không tìm thấy sản phẩm.")
    await engine.broadcast_state()
    return {"ok": True}


# --- Scripts ---
@app.get("/api/scripts")
def api_list_scripts(product_id: int | None = None) -> list[dict[str, Any]]:
    blocks = db.list_scripts(product_id=product_id)
    s = db.get_settings()
    for b in blocks:
        chunks = split_into_sentence_chunks(b["content"], int(s["chunk_min_words"]), int(s["chunk_max_words"]))
        b["chunk_count"] = len(chunks)
        b["word_count"] = len(b["content"].split())
        b["est_seconds"] = round(b["word_count"] / 2.85, 1)
    return blocks


@app.post("/api/scripts")
def api_create_script(body: ScriptBlockIn) -> dict[str, Any]:
    return db.create_script(body.model_dump())


@app.put("/api/scripts/{sid}")
def api_update_script(sid: int, body: dict[str, Any]) -> dict[str, Any]:
    allowed = {k: v for k, v in body.items() if k in ("category", "title", "content", "audio_file", "sort_order", "enabled", "angle")}
    updated = db.update_script(sid, allowed)
    if not updated:
        raise HTTPException(404, "Không tìm thấy đoạn kịch bản.")
    return updated


@app.delete("/api/scripts/{sid}")
def api_delete_script(sid: int) -> dict[str, Any]:
    if not db.delete_script(sid):
        raise HTTPException(404, "Không tìm thấy đoạn kịch bản.")
    return {"ok": True}


@app.post("/api/scripts/generate")
async def api_generate_scripts(body: GenerateScriptsRequest) -> dict[str, Any]:
    product = db.get_product(body.product_id)
    if not product:
        raise HTTPException(404, "Không tìm thấy sản phẩm.")
    settings = db.get_settings()
    used_offline = body.use_offline_template or not (settings.get("llm_api_key") or "").strip()
    usage: dict[str, Any] = {"prompt_tokens": 0, "cached_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}
    latency_ms = 0.0

    if used_offline and not body.use_offline_template and settings.get("llm_provider") != "custom":
        # Friendly fallback only if user asked offline; otherwise tell them clearly
        blocks = generate_offline_script_blocks(product, count=body.count, angle=body.angle)
        note = "Chưa nhập API Key LLM → đã sinh bộ kịch bản mẫu offline (0 token) từ mô tả sản phẩm."
    elif body.use_offline_template:
        blocks = generate_offline_script_blocks(product, count=body.count, angle=body.angle)
        note = "Đã sinh bộ kịch bản mẫu offline (0 token)."
    else:
        try:
            catalog = db.list_products()
            banned = db.list_banned_words(enabled_only=True)
            blocks, usage, latency_ms = await generate_script_blocks(
                settings, product, catalog, banned, count=body.count, angle=body.angle
            )
            engine._record_llm_usage(usage, latency_ms)
            note = f"Đã sinh {len(blocks)} đoạn bằng {settings['llm_model']} ({latency_ms:.0f} ms, ${usage['cost_usd']:.4f})."
        except Exception as e:
            raise HTTPException(400, f"Lỗi gọi LLM: {e}") from e

    # Clean banned words automatically on generated content
    banned = db.list_banned_words(enabled_only=True)
    for b in blocks:
        cleaned, _, _ = apply_banned_words(b["content"], banned)
        b["content"] = cleaned or b["content"]

    saved = db.replace_or_append_scripts(body.product_id, blocks, body.angle, replace=body.replace_existing)
    if engine._active_product_id == body.product_id:
        engine._refill_script_queue(force_reset=True)
    await engine.log("INFO", "SCRIPT", note)
    await engine.broadcast_state()
    return {"ok": True, "note": note, "used_offline": used_offline, "usage": usage, "scripts": api_list_scripts(body.product_id), "total": len(saved)}


# --- FAQs ---
@app.get("/api/faqs")
def api_list_faqs() -> list[dict[str, Any]]:
    return db.list_faqs()


@app.post("/api/faqs")
def api_create_faq(body: FaqIn) -> dict[str, Any]:
    return db.create_faq(body.model_dump())


@app.put("/api/faqs/{fid}")
def api_update_faq(fid: int, body: FaqIn) -> dict[str, Any]:
    f = db.update_faq(fid, body.model_dump())
    if not f:
        raise HTTPException(404, "Không tìm thấy FAQ.")
    return f


@app.delete("/api/faqs/{fid}")
def api_delete_faq(fid: int) -> dict[str, Any]:
    if not db.delete_faq(fid):
        raise HTTPException(404, "Không tìm thấy FAQ.")
    return {"ok": True}


# --- Pronunciations & Banned Words ---
@app.get("/api/pronunciations")
def api_list_pron() -> list[dict[str, Any]]:
    return db.list_pronunciations()


@app.post("/api/pronunciations")
def api_create_pron(body: PronunciationIn) -> dict[str, Any]:
    return db.create_pronunciation(body.model_dump())


@app.put("/api/pronunciations/{rid}")
def api_update_pron(rid: int, body: PronunciationIn) -> dict[str, Any]:
    r = db.update_pronunciation(rid, body.model_dump())
    if not r:
        raise HTTPException(404, "Không tìm thấy quy tắc.")
    return r


@app.delete("/api/pronunciations/{rid}")
def api_delete_pron(rid: int) -> dict[str, Any]:
    if not db.delete_pronunciation(rid):
        raise HTTPException(404, "Không tìm thấy quy tắc.")
    return {"ok": True}


@app.get("/api/banned-words")
def api_list_banned() -> list[dict[str, Any]]:
    return db.list_banned_words()


@app.post("/api/banned-words")
def api_create_banned(body: BannedWordIn) -> dict[str, Any]:
    return db.create_banned_word(body.model_dump())


@app.put("/api/banned-words/{bid}")
def api_update_banned(bid: int, body: BannedWordIn) -> dict[str, Any]:
    r = db.update_banned_word(bid, body.model_dump())
    if not r:
        raise HTTPException(404, "Không tìm thấy quy tắc.")
    return r


@app.delete("/api/banned-words/{bid}")
def api_delete_banned(bid: int) -> dict[str, Any]:
    if not db.delete_banned_word(bid):
        raise HTTPException(404, "Không tìm thấy quy tắc.")
    return {"ok": True}


@app.post("/api/test/pipeline")
def api_test_pipeline(body: TestPipelineRequest) -> dict[str, Any]:
    return engine.dry_run_comment(body.nickname, body.comment)


@app.post("/api/test/text-guard")
def api_test_text_guard(body: TestTextGuardRequest) -> dict[str, Any]:
    banned = db.list_banned_words(enabled_only=True)
    pron = db.list_pronunciations(enabled_only=True)
    s = db.get_settings()
    cleaned, matches, blocked = apply_banned_words(body.text, banned)
    tts_out = normalize_for_tts(cleaned, pron, bool(s.get("auto_number_normalize", True))) if cleaned else ""
    chunks = split_into_sentence_chunks(cleaned, int(s["chunk_min_words"]), int(s["chunk_max_words"])) if cleaned else []
    return {
        "original": body.text,
        "after_guard": cleaned,
        "matches": matches,
        "blocked": blocked,
        "after_tts_normalize": tts_out,
        "chunks": chunks,
    }


# --- Comments & TikTok ---
@app.get("/api/comments")
def api_list_comments(limit: int = Query(default=100, le=200)) -> list[dict[str, Any]]:
    return engine.comment_feed[:limit]


@app.post("/api/comments/simulate")
async def api_simulate_comment(body: SimulateCommentRequest) -> dict[str, Any]:
    return await engine.ingest_event(body.model_dump())


@app.post("/api/comments/manual-reply")
async def api_manual_reply(body: ManualReplyRequest) -> dict[str, Any]:
    await engine.manual_reply(body.nickname, body.comment, body.reply_text, interrupt=body.interrupt)
    return {"ok": True}


@app.post("/api/tiktok/connect")
async def api_tiktok_connect(body: TiktokConnectRequest) -> dict[str, Any]:
    db.update_settings(
        {
            "tiktok_username": body.username,
            "tiktok_mode": body.mode,
            "eulerstream_api_key": body.eulerstream_api_key,
        }
    )
    try:
        st = await engine.tiktok.connect(body.username, body.mode, engine.ingest_event, body.eulerstream_api_key)
    except Exception as e:
        raise HTTPException(400, str(e)) from e
    await engine.log("INFO", "TIKTOK", f"Kết nối TikTok ({body.mode}): @{st['username'] or 'simulator'}")
    await engine.broadcast_state()
    return st


@app.post("/api/tiktok/disconnect")
async def api_tiktok_disconnect() -> dict[str, Any]:
    await engine.tiktok.disconnect()
    await engine.log("INFO", "TIKTOK", "Đã ngắt kết nối TikTok.")
    await engine.broadcast_state()
    return engine.tiktok.status_dict()


# --- TTS & LLM Test ---
@app.post("/api/tts/test")
async def api_tts_test(body: TtsTestRequest) -> dict[str, Any]:
    s = db.get_settings()
    pron = db.list_pronunciations(enabled_only=True)
    norm = normalize_for_tts(body.text, pron, bool(s.get("auto_number_normalize", True)))
    try:
        res = await synthesize_speech(
            norm,
            s,
            engine_override=body.engine,
            voice_override=body.voice,
            ref_audio_override=body.ref_audio,
            use_cache=False,
        )
    except Exception as e:
        raise HTTPException(400, f"TTS lỗi: {e}") from e
    return {
        "ok": True,
        "normalized_text": norm,
        "url": res["url"],
        "duration_sec": res["duration_sec"],
        "latency_ms": res["latency_ms"],
        "rtf": res["rtf"],
        "engine": res["engine"],
    }


@app.post("/api/tts/clear-cache")
def api_tts_clear_cache() -> dict[str, Any]:
    removed = cleanup_audio_cache(max_files=0)
    return {"ok": True, "removed": removed}


@app.post("/api/llm/test")
async def api_llm_test() -> dict[str, Any]:
    try:
        return await test_llm_connection(db.get_settings())
    except Exception as e:
        raise HTTPException(400, str(e)) from e


# --- Media / Voice / Music ---
@app.get("/api/media")
async def api_list_media() -> dict[str, Any]:
    return {
        "videos": await list_media(),
        "voices": list_voices(),
        "music": list_music(),
        "audio_scripts": list_audio_scripts(),
    }


@app.post("/api/media/upload")
async def api_upload_media(kind: str = Query(default="video"), file: UploadFile = File(...)) -> dict[str, Any]:
    name = safe_filename(file.filename or "upload.bin")
    folder_map = {
        "video": (MEDIA_DIR, "media"),
        "voice": (VOICES_DIR, "voices"),
        "music": (MUSIC_DIR, "music"),
        "audio_script": (AUDIO_SCRIPTS_DIR, "audio-scripts"),
    }
    folder, url_prefix = folder_map.get(kind, (MEDIA_DIR, "media"))
    dst = folder / name
    with dst.open("wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    await engine.log("INFO", "MEDIA", f"Đã tải lên ({kind}): {name}")
    if kind == "video":
        return await probe_video(dst)
    return {"filename": name, "url": f"/{url_prefix}/{name}"}


@app.post("/api/media/convert")
async def api_convert_media(body: ConvertMediaRequest) -> dict[str, Any]:
    try:
        info = await convert_video_for_rtx3060(body.filename, body.width, body.height, body.fps)
    except Exception as e:
        raise HTTPException(400, str(e)) from e
    await engine.log("INFO", "MEDIA", f"Đã chuẩn hóa video: {info['filename']} ({info['est_ram_gb']} GB RAM ước tính)")
    return info


@app.post("/api/media/extract-voice")
async def api_extract_voice(body: ExtractVoiceRequest) -> dict[str, Any]:
    try:
        info = await extract_voice_sample(body.filename, body.start_sec, body.duration_sec)
    except Exception as e:
        raise HTTPException(400, str(e)) from e
    await engine.log("INFO", "MEDIA", f"Đã tách mẫu giọng: {info['filename']} ({info['duration_sec']}s)")
    return info


@app.delete("/api/media/{kind}/{filename}")
def api_delete_media(kind: str, filename: str) -> dict[str, Any]:
    folder = {"video": MEDIA_DIR, "voice": VOICES_DIR, "music": MUSIC_DIR, "audio_script": AUDIO_SCRIPTS_DIR}.get(kind)
    if not folder:
        raise HTTPException(400, "Loại file không hợp lệ.")
    target = folder / Path(filename).name
    if not target.exists():
        raise HTTPException(404, "Không tìm thấy file.")
    target.unlink()
    return {"ok": True}


# --- LiveTalking ---
@app.get("/api/livetalking/health")
async def api_lt_health() -> dict[str, Any]:
    s = db.get_settings()
    engine.livetalking.api_key = str(s.get("livetalking_api_key") or "")
    res = await engine.livetalking.check_health(s["livetalking_url"])
    await engine.broadcast_state()
    return res


@app.post("/api/livetalking/offer")
async def api_lt_offer(body: LiveTalkingOfferRequest) -> dict[str, Any]:
    if engine.livetalking.stage_ready:
        raise HTTPException(409, "Đã có đầu ra LiveTalking")
    s = db.get_settings()
    engine.livetalking.api_key = str(s.get("livetalking_api_key") or "")
    try:
        data = await engine.livetalking.proxy_offer(s["livetalking_url"], body.sdp, body.type)
        await engine.broadcast_state()
        return data
    except Exception as e:
        raise HTTPException(502, f"LiveTalking WebRTC offer lỗi: {e}") from e


@app.post("/api/livetalking/session")
async def api_lt_session(body: LiveTalkingSessionRequest) -> dict[str, Any]:
    if not engine.livetalking.claim(body.sessionid):
        raise HTTPException(409, "Phiên phát đang được sử dụng hoặc đã hết hạn")
    async def refresh_expiry():
        await asyncio.sleep(9.1)
        if not engine.livetalking.stage_ready:
            await engine.broadcast_state()

    asyncio.create_task(refresh_expiry())
    await engine.broadcast_state()
    return {"ok": True, "sessionid": engine.livetalking.sessionid}


@app.post("/api/livetalking/action")
async def api_lt_action(body: LiveTalkingActionRequest) -> dict[str, Any]:
    s = db.get_settings()
    engine.livetalking.api_key = str(s.get("livetalking_api_key") or "")
    if not engine.livetalking.stage_ready:
        raise HTTPException(409, "Chưa có phiên phát LiveTalking đang hoạt động (mở /stage trong OBS trước).")
    try:
        data = await engine.livetalking.set_audiotype(s["livetalking_url"], body.audiotype, body.reinit)
        await engine.log("INFO", "LIVETALKING", f"Đã chuyển hành động avatar sang audiotype={body.audiotype}")
        await engine.broadcast_state()
        return {"ok": True, "audiotype": body.audiotype, "data": data}
    except Exception as e:
        raise HTTPException(400, f"Lỗi đổi hành động LiveTalking: {e}") from e


@app.post("/api/livetalking/record")
async def api_lt_record(body: LiveTalkingRecordRequest) -> dict[str, Any]:
    s = db.get_settings()
    engine.livetalking.api_key = str(s.get("livetalking_api_key") or "")
    if not engine.livetalking.stage_ready:
        raise HTTPException(409, "Chưa có phiên phát LiveTalking đang hoạt động.")
    try:
        data = await engine.livetalking.record(s["livetalking_url"], body.start)
        await engine.log("INFO", "LIVETALKING", "Bắt đầu quay clip trên server LiveTalking." if body.start else "Đã dừng quay clip (data/record_lasted.mp4).")
        await engine.broadcast_state()
        return {"ok": True, "recording": body.start, "data": data}
    except Exception as e:
        raise HTTPException(400, f"Lỗi ghi hình LiveTalking: {e}") from e


# --- Comment Moderation & Blocked Users ---
@app.post("/api/comments/{entry_id}/moderate")
async def api_moderate_comment(entry_id: str, body: ModerateCommentRequest) -> dict[str, Any]:
    upd = await engine.moderate_comment(entry_id, body.action)
    if not upd:
        raise HTTPException(404, "Bình luận không còn ở trạng thái chờ duyệt.")
    return upd


@app.get("/api/blocked-users")
def api_list_blocked_users() -> list[dict[str, Any]]:
    return db.list_blocked_users()


@app.post("/api/blocked-users")
async def api_block_user(body: BlockedUserIn) -> dict[str, Any]:
    try:
        u = db.block_user(body.nickname, body.reason)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    await engine.log("INFO", "GUARD", f"Đã chặn nick @{u['nickname']} ({body.reason or 'thủ công'})")
    return u


@app.delete("/api/blocked-users/{uid}")
def api_unblock_user(uid: int) -> dict[str, Any]:
    if not db.unblock_user(uid):
        raise HTTPException(404, "Không tìm thấy người dùng bị chặn.")
    return {"ok": True}


# --- Personas ---
@app.get("/api/personas")
def api_list_personas() -> list[dict[str, Any]]:
    return db.list_personas()


@app.post("/api/personas")
async def api_create_persona(body: PersonaIn) -> dict[str, Any]:
    p = db.create_persona(body.model_dump())
    await engine.broadcast_state()
    return p


@app.put("/api/personas/{pid}")
async def api_update_persona(pid: int, body: PersonaIn) -> dict[str, Any]:
    p = db.update_persona(pid, body.model_dump())
    if not p:
        raise HTTPException(404, "Không tìm thấy hồ sơ MC.")
    await engine.broadcast_state()
    return p


@app.post("/api/personas/{pid}/activate")
async def api_activate_persona(pid: int) -> dict[str, Any]:
    p = db.activate_persona(pid)
    if not p:
        raise HTTPException(404, "Không tìm thấy hồ sơ MC.")
    await engine.log("INFO", "SYSTEM", f"Đã đổi hồ sơ MC sang: {p['name']} ({p['host_name']})")
    await engine.broadcast_state()
    return p


@app.delete("/api/personas/{pid}")
def api_delete_persona(pid: int) -> dict[str, Any]:
    if not db.delete_persona(pid):
        raise HTTPException(404, "Không tìm thấy hồ sơ MC.")
    return {"ok": True}


# --- Scheduled Announcements ---
@app.get("/api/announcements")
def api_list_announcements() -> list[dict[str, Any]]:
    return db.list_announcements()


@app.post("/api/announcements")
def api_create_announcement(body: AnnouncementIn) -> dict[str, Any]:
    return db.create_announcement(body.model_dump())


@app.put("/api/announcements/{aid}")
def api_update_announcement(aid: int, body: AnnouncementIn) -> dict[str, Any]:
    a = db.update_announcement(aid, body.model_dump())
    if not a:
        raise HTTPException(404, "Không tìm thấy câu nhắc.")
    return a


@app.post("/api/announcements/{aid}/fire")
async def api_fire_announcement(aid: int) -> dict[str, Any]:
    items = [a for a in db.list_announcements() if a["id"] == aid]
    if not items:
        raise HTTPException(404, "Không tìm thấy câu nhắc.")
    ann = items[0]
    db.mark_announcement_fired(aid)
    engine.enqueue_text(ann["content"], priority=int(ann.get("priority") or 2), source="announce", label=f"Nhắc • {ann['title']}")
    await engine.broadcast_state()
    return {"ok": True}


@app.delete("/api/announcements/{aid}")
def api_delete_announcement(aid: int) -> dict[str, Any]:
    if not db.delete_announcement(aid):
        raise HTTPException(404, "Không tìm thấy câu nhắc.")
    return {"ok": True}


# --- Knowledge Base (RAG) ---
@app.get("/api/kb")
def api_list_kb() -> list[dict[str, Any]]:
    return db.list_kb_docs()


@app.post("/api/kb")
def api_create_kb(body: KbDocIn) -> dict[str, Any]:
    return db.create_kb_doc(body.title.strip(), body.content, enabled=body.enabled)


@app.post("/api/kb/upload")
async def api_upload_kb(file: UploadFile = File(...), title: str = Query(default="")) -> dict[str, Any]:
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(400, "File tài liệu tối đa 2 MB (.txt, .md, .csv).")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", errors="ignore")
    fname = safe_filename(file.filename or "doc.txt")
    doc_title = title.strip() or Path(fname).stem
    doc = db.create_kb_doc(doc_title, text, filename=fname, enabled=1)
    await engine.log("INFO", "KB", f"Đã nạp tài liệu Kho tri thức: {doc['title']} ({doc['chunk_count']} đoạn)")
    return doc


@app.put("/api/kb/{did}")
def api_update_kb(did: int, body: KbDocIn) -> dict[str, Any]:
    d = db.update_kb_doc(did, body.title.strip(), body.content, enabled=body.enabled)
    if not d:
        raise HTTPException(404, "Không tìm thấy tài liệu.")
    return d


@app.delete("/api/kb/{did}")
def api_delete_kb(did: int) -> dict[str, Any]:
    if not db.delete_kb_doc(did):
        raise HTTPException(404, "Không tìm thấy tài liệu.")
    return {"ok": True}


@app.post("/api/kb/search")
def api_search_kb(body: KbSearchRequest) -> dict[str, Any]:
    docs = db.list_kb_docs(enabled_only=True)
    hits = search_kb(body.query, docs, top_k=body.top_k, min_score=0.05)
    return {"query": body.query, "hits": hits}


# --- OBS Studio WebSocket v5 ---
@app.get("/api/obs/overview")
async def api_obs_overview() -> dict[str, Any]:
    try:
        return await engine.obs.get_overview()
    except Exception as e:
        return {"connected": False, "error": str(e), "scenes": [], "items": [], "stats": {}}


@app.post("/api/obs/connect")
async def api_obs_connect(body: ObsConnectRequest) -> dict[str, Any]:
    db.update_settings({"obs_host": body.host, "obs_port": body.port, "obs_password": body.password})
    try:
        st = await engine.obs.connect(body.host, body.port, body.password)
    except Exception as e:
        raise HTTPException(400, str(e)) from e
    await engine.log("INFO", "OBS", f"Đã kết nối OBS Studio {st.get('obs_version', '')} ({body.host}:{body.port})")
    await engine.broadcast_state()
    return await engine.obs.get_overview()


@app.post("/api/obs/disconnect")
async def api_obs_disconnect() -> dict[str, Any]:
    await engine.obs.disconnect()
    await engine.log("INFO", "OBS", "Đã ngắt kết nối OBS Studio.")
    await engine.broadcast_state()
    return {"connected": False}


@app.post("/api/obs/setup-scene")
async def api_obs_setup_scene(body: ObsSetupSceneRequest) -> dict[str, Any]:
    s = db.get_settings()
    stage_url = body.stage_url or "http://127.0.0.1:8765/stage"
    try:
        res = await engine.obs.setup_ai_live_scene(
            body.scene_name, body.source_name, stage_url, body.width, body.height
        )
    except Exception as e:
        raise HTTPException(400, str(e)) from e
    db.update_settings(
        {
            "obs_scene_name": body.scene_name,
            "obs_source_name": body.source_name,
            "obs_width": body.width,
            "obs_height": body.height,
        }
    )
    await engine.log("INFO", "OBS", f"Đã tạo Scene '{body.scene_name}' + Browser Source trỏ {stage_url}")
    return res


@app.post("/api/obs/scene")
async def api_obs_scene(body: ObsSceneSwitchRequest) -> dict[str, Any]:
    try:
        await engine.obs.call("SetCurrentProgramScene", {"sceneName": body.scene_name})
        return await engine.obs.get_overview()
    except Exception as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/obs/source-visible")
async def api_obs_source_visible(body: ObsSourceToggleRequest) -> dict[str, Any]:
    try:
        await engine.obs.call(
            "SetSceneItemEnabled",
            {"sceneName": body.scene_name, "sceneItemId": body.item_id, "sceneItemEnabled": body.visible},
        )
        return await engine.obs.get_overview()
    except Exception as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/obs/virtual-cam")
async def api_obs_vcam(body: ObsToggleRequest) -> dict[str, Any]:
    try:
        await engine.obs.call("StartVirtualCam" if body.enabled else "StopVirtualCam")
        await engine.log("INFO", "OBS", "Đã BẬT Virtual Camera." if body.enabled else "Đã TẮT Virtual Camera.")
        return await engine.obs.get_overview()
    except Exception as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/obs/record")
async def api_obs_record(body: ObsToggleRequest) -> dict[str, Any]:
    try:
        await engine.obs.call("StartRecord" if body.enabled else "StopRecord")
        return await engine.obs.get_overview()
    except Exception as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/obs/stream")
async def api_obs_stream(body: ObsToggleRequest) -> dict[str, Any]:
    try:
        await engine.obs.call("StartStream" if body.enabled else "StopStream")
        return await engine.obs.get_overview()
    except Exception as e:
        raise HTTPException(400, str(e)) from e


# --- Stats, Logs, Export/Import ---
@app.post("/api/stats/reset")
async def api_reset_stats() -> dict[str, Any]:
    engine._stats = db.reset_stats()
    engine._latency_samples.clear()
    engine._tts_samples.clear()
    engine._llm_samples.clear()
    await engine.broadcast_state()
    return engine.computed_stats()


@app.get("/api/logs")
def api_logs(limit: int = Query(default=150, le=500)) -> list[dict[str, Any]]:
    return db.list_logs(limit)


@app.delete("/api/logs")
def api_clear_logs() -> dict[str, Any]:
    db.clear_logs()
    return {"ok": True}


@app.get("/api/logs/sessions")
def api_log_sessions() -> list[dict[str, Any]]:
    files = sorted(LOGS_DIR.glob("session_*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"filename": f.name, "size_kb": round(f.stat().st_size / 1024, 1)} for f in files[:30]]


@app.get("/api/logs/sessions/{filename}")
def api_download_session_log(filename: str) -> FileResponse:
    target = LOGS_DIR / Path(filename).name
    if not target.exists():
        raise HTTPException(404, "Không tìm thấy file log.")
    return FileResponse(str(target), filename=target.name, media_type="application/x-ndjson")


@app.get("/api/export")
def api_export(include_secrets: bool = False) -> JSONResponse:
    return JSONResponse(db.export_snapshot(include_secrets=include_secrets))


@app.post("/api/import")
async def api_import(body: ImportSnapshotRequest) -> dict[str, Any]:
    db.import_snapshot(body.snapshot)
    engine._refill_script_queue(force_reset=True)
    await engine.log("INFO", "SYSTEM", "Đã nhập cấu hình & dữ liệu từ file JSON.")
    await engine.broadcast_state()
    return {"ok": True}


# --- Serve built React frontend (SPA) ---
if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(404, "Endpoint không tồn tại.")
    if full_path:
        candidate = (FRONTEND_DIST / full_path).resolve()
        if str(candidate).startswith(str(FRONTEND_DIST.resolve())) and candidate.is_file():
            return FileResponse(str(candidate))
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return JSONResponse(
        {
            "message": "Frontend chưa được build. Chạy `cd frontend && npm run build` hoặc mở Vite dev server ở http://127.0.0.1:5173"
        }
    )
