from __future__ import annotations

import asyncio
import datetime
import json
import random
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import WebSocket

from ..config import LOGS_DIR, VND_PER_USD
from ..database import Database
from .livetalking_client import LiveTalkingClient
from .llm_client import (
    generate_offline_script_blocks,
    is_deepseek_peak_now,
    paraphrase_script_blocks,
    reply_comment_batch,
)
from .obs_client import ObsWebSocketClient
from .scope_guard import classify_comment_scope, render_guard_template, search_kb
from .text_pipeline import (
    apply_banned_words,
    detect_priority,
    estimate_speech_seconds,
    format_call_name,
    is_noise_comment,
    match_faq,
    normalize_for_tts,
    render_faq_template,
    sanitize_nickname,
    split_into_sentence_chunks,
    strip_diacritics,
)
from .tiktok_connector import TikTokConnector, send_reply_webhook
from .tts_service import cleanup_audio_cache, prepare_script_audio, synthesize_speech

_ANGLES = [
    "tổng quan",
    "giá hời & tiết kiệm",
    "an toàn cho gia đình & mẹ bỉm",
    "tiện lợi văn phòng & cuộc sống",
    "flash sale & quà tặng",
]


@dataclass
class QueueItem:
    id: str
    priority: int  # 0=closing/urgent, 1=comment/manual, 2=join, 3=script
    seq: int
    source: str  # script | human_audio | announce | faq | llm | manual | join | gift | fallback | guard
    display_text: str
    tts_text: str
    label: str = ""
    prebuilt_audio_file: str = ""
    reply_to_nickname: str = ""
    reply_to_comment: str = ""
    comment_ts: float = 0.0
    created_at: float = field(default_factory=time.time)
    started_at: float = 0.0
    tts_status: str = "pending"  # pending | generating | ready | failed
    audio_path: Path | None = None
    audio_url: str = ""
    duration_sec: float = 0.0
    tts_cached: bool = False
    tts_ms: float = 0.0
    tts_error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "priority": self.priority,
            "seq": self.seq,
            "source": self.source,
            "display_text": self.display_text,
            "tts_text": self.tts_text,
            "label": self.label,
            "prebuilt_audio_file": self.prebuilt_audio_file,
            "reply_to_nickname": self.reply_to_nickname,
            "reply_to_comment": self.reply_to_comment,
            "comment_ts": self.comment_ts,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "tts_status": self.tts_status,
            "audio_url": self.audio_url,
            "duration_sec": self.duration_sec or estimate_speech_seconds(self.display_text),
            "tts_cached": self.tts_cached,
            "tts_ms": self.tts_ms,
            "tts_error": self.tts_error,
        }


class LiveEngine:
    """Zero-stutter live orchestration engine with priority queue, look-ahead prefetch & 4-tier comment pipeline."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.livetalking = LiveTalkingClient()
        self.obs = ObsWebSocketClient()
        self.tiktok = TikTokConnector()

        self.state: str = "idle"  # idle | running | paused
        self.started_at: float = 0.0
        self.playback_error = ""
        self.active_item: QueueItem | None = None
        self.queue: list[QueueItem] = []
        self._seq: int = 0
        self._script_cursor: int = 0
        self._script_order: list[int] = []
        self._active_product_id: int | None = None
        self._paraphrase_inflight: bool = False

        self.comment_feed: list[dict[str, Any]] = []
        self._recent_questions: list[str] = []
        self._dedup_map: dict[str, float] = {}
        self._user_last_reply: dict[str, float] = {}
        self._llm_call_timestamps: list[float] = []
        self._last_greet_ts: float = 0.0
        self._last_off_topic_ts: float = 0.0
        self._last_rotate_ts: float = 0.0
        self._batch_buffer: list[dict[str, Any]] = []
        self._batch_started_at: float = 0.0
        self._pending_moderation: dict[str, dict[str, Any]] = {}

        self._ws_clients: set[WebSocket] = set()
        self._tasks: list[asyncio.Task[None]] = []
        self._chunk_done_event = asyncio.Event()
        self._interrupt_event = asyncio.Event()
        self._queue_changed = asyncio.Event()
        self._session_log_path: Path | None = None
        self._stats = self.db.get_stats()
        self._latency_samples: list[float] = []
        self._tts_samples: list[float] = []
        self._llm_samples: list[float] = []

    # --- WebSocket Hub ---
    async def register_ws(self, ws: WebSocket) -> None:
        await ws.accept()
        self._ws_clients.add(ws)
        await self._send_safe(ws, {"type": "state", "data": self.snapshot()})

    def unregister_ws(self, ws: WebSocket) -> None:
        self._ws_clients.discard(ws)

    async def _send_safe(self, ws: WebSocket, payload: dict[str, Any]) -> None:
        try:
            await ws.send_text(json.dumps(payload, ensure_ascii=False))
        except Exception:
            self._ws_clients.discard(ws)

    async def broadcast(self, event_type: str, data: Any) -> None:
        if not self._ws_clients:
            return
        msg = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
        dead: list[WebSocket] = []
        for ws in list(self._ws_clients):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._ws_clients.discard(ws)

    async def broadcast_state(self) -> None:
        await self.broadcast("state", self.snapshot())

    # --- Logging ---
    def _write_session_jsonl(self, event: str, payload: dict[str, Any]) -> None:
        if not self._session_log_path:
            return
        try:
            rec = {"ts": time.time(), "event": event, **payload}
            with self._session_log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass

    async def log(self, level: str, category: str, message: str) -> None:
        entry = self.db.add_log(level, category, message)
        self._write_session_jsonl("log", entry)
        await self.broadcast("log", entry)

    # --- Lifecycle ---
    async def start(self) -> dict[str, Any]:
        if self.state == "running":
            return self.snapshot()
        self.playback_error = ""
        for q in self.queue:
            if q.tts_status == "failed" or (self.state == "idle" and q.tts_status == "generating"):
                q.tts_status = "pending"
        if self.state == "paused":
            self.state = "running"
            await self.log("INFO", "ENGINE", "Tiếp tục phiên live.")
            await self.broadcast_state()
            return self.snapshot()

        self.state = "running"
        self.started_at = time.time()
        self._last_rotate_ts = self.started_at
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self._session_log_path = LOGS_DIR / f"session_{stamp}.jsonl"
        self._interrupt_event.clear()
        self._chunk_done_event.clear()
        settings = self.db.get_settings()
        if isinstance(settings, dict):
            self.livetalking.api_key = str(settings.get("livetalking_api_key") or "")
        self._refill_script_queue(force_reset=False)

        self._tasks = [
            asyncio.create_task(self._prefetch_loop(), name="prefetch"),
            asyncio.create_task(self._batcher_loop(), name="batcher"),
            asyncio.create_task(self._scheduler_loop(), name="scheduler"),
            asyncio.create_task(self._playback_loop(), name="playback"),
        ]
        await self.log("INFO", "ENGINE", "Bắt đầu phiên live AI.")
        await self.broadcast_state()
        return self.snapshot()

    async def pause(self) -> dict[str, Any]:
        if self.state == "running":
            self.state = "paused"
            await self.log("INFO", "ENGINE", "Tạm dừng phiên live (sẽ dừng sau câu hiện tại).")
            await self.broadcast_state()
        return self.snapshot()

    async def stop(self) -> dict[str, Any]:
        if self.state == "idle":
            return self.snapshot()
        self.state = "idle"
        self._interrupt_event.set()
        self._chunk_done_event.set()
        for t in self._tasks:
            t.cancel()
        for t in self._tasks:
            try:
                await t
            except BaseException:
                pass
        self._tasks.clear()
        settings = self.db.get_settings()
        if settings.get("avatar_mode") == "livetalking":
            await self.livetalking.interrupt(settings["livetalking_url"])
        self.active_item = None
        self._batch_buffer.clear()
        await self.broadcast("stop_audio", {})
        self.db.save_stats(self._stats)
        cleanup_audio_cache()
        await self.log("INFO", "ENGINE", "Đã dừng phiên live.")
        await self.broadcast_state()
        return self.snapshot()

    async def skip_current(self) -> None:
        self._interrupt_event.set()
        self._chunk_done_event.set()
        settings = self.db.get_settings()
        if settings.get("avatar_mode") == "livetalking":
            await self.livetalking.interrupt(settings["livetalking_url"])
        await self.broadcast("stop_audio", {})

    def notify_chunk_done(self, item_id: str) -> None:
        if self.active_item and self.active_item.id == item_id:
            self._chunk_done_event.set()

    # --- Queue Helpers ---
    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def _sort_queue(self) -> None:
        self.queue.sort(key=lambda x: (x.priority, x.seq))

    def _prepare_spoken_chunks(self, raw_text: str, settings: dict[str, Any]) -> tuple[list[tuple[str, str]], bool]:
        banned = self.db.list_banned_words(enabled_only=True)
        cleaned, _, blocked = apply_banned_words(raw_text, banned)
        if blocked or not cleaned:
            return [], True
        pron = self.db.list_pronunciations(enabled_only=True)
        auto_num = bool(settings.get("auto_number_normalize", True))
        min_w = int(settings.get("chunk_min_words") or 7)
        max_w = int(settings.get("chunk_max_words") or 24)
        chunks = split_into_sentence_chunks(cleaned, min_words=min_w, max_words=max_w)
        out = [(c, normalize_for_tts(c, pron, auto_numbers=auto_num)) for c in chunks]
        return out, False

    def enqueue_text(
        self,
        raw_text: str,
        priority: int,
        source: str,
        label: str = "",
        reply_to_nickname: str = "",
        reply_to_comment: str = "",
        comment_ts: float = 0.0,
    ) -> list[QueueItem]:
        settings = self.db.get_settings()
        pairs, blocked = self._prepare_spoken_chunks(raw_text, settings)
        if blocked or not pairs:
            return []
        added: list[QueueItem] = []
        for disp, tts_txt in pairs:
            item = QueueItem(
                id=uuid.uuid4().hex[:12],
                priority=priority,
                seq=self._next_seq(),
                source=source,
                display_text=disp,
                tts_text=tts_txt,
                label=label,
                reply_to_nickname=reply_to_nickname,
                reply_to_comment=reply_to_comment,
                comment_ts=comment_ts,
                duration_sec=estimate_speech_seconds(disp),
            )
            self.queue.append(item)
            added.append(item)
        self._sort_queue()
        self._queue_changed.set()
        return added

    async def speak_now(self, text: str, priority: int = 0, interrupt: bool = False, label: str = "Nói thủ công") -> list[dict[str, Any]]:
        items = self.enqueue_text(text, priority=priority, source="manual", label=label)
        if interrupt and self.active_item:
            await self.skip_current()
        if self.state == "idle" and items:
            # Allow one-shot preview even when stopped
            await self.start()
        await self.broadcast_state()
        return [i.to_dict() for i in items]

    def remove_queue_item(self, item_id: str) -> bool:
        before = len(self.queue)
        self.queue = [x for x in self.queue if x.id != item_id]
        return len(self.queue) != before

    def clear_script_queue(self) -> None:
        self.queue = [x for x in self.queue if x.source not in ("script", "human_audio")]
        self._script_order.clear()
        self._script_cursor = 0

    def _refill_script_queue(self, force_reset: bool = False) -> None:
        product = self.db.get_pinned_product()
        if not product:
            return
        pid = int(product["id"])
        if force_reset or self._active_product_id != pid:
            self._active_product_id = pid
            self._script_order = []
            self._script_cursor = 0
            self.queue = [x for x in self.queue if x.source not in ("script", "human_audio")]

        p3_count = sum(1 for x in self.queue if x.source in ("script", "human_audio"))
        if p3_count >= 5:
            return

        blocks = self.db.list_scripts(product_id=pid, enabled_only=True)
        if not blocks:
            # Safety fallback: generate offline blocks if product has none
            gen = generate_offline_script_blocks(product, count=8, angle="tổng quan")
            blocks = self.db.replace_or_append_scripts(pid, gen, "tổng quan", replace=False)

        block_map = {int(b["id"]): b for b in blocks}
        while sum(1 for x in self.queue if x.source in ("script", "human_audio")) < 6:
            if not self._script_order or self._script_cursor >= len(self._script_order):
                if self._script_order:
                    self._stats["script_cycles"] += 1
                    self.db.save_stats(self._stats)
                    self._maybe_trigger_paraphrase(product)
                ids = [int(b["id"]) for b in blocks]
                self._script_order = ids
                self._script_cursor = 0

            bid = self._script_order[self._script_cursor]
            self._script_cursor += 1
            blk = block_map.get(bid)
            if not blk:
                continue
            audio_file = str(blk.get("audio_file") or "").strip()
            label = f"{blk.get('category', 'Kịch bản')} • {blk.get('title', '')}".strip(" •")
            if audio_file:
                item = QueueItem(
                    id=uuid.uuid4().hex[:12],
                    priority=3,
                    seq=self._next_seq(),
                    source="human_audio",
                    display_text=(blk.get("content") or f"[Thu âm thật: {audio_file}]").strip(),
                    tts_text="",
                    label=f"Thu âm thật • {blk.get('title', audio_file)}",
                    prebuilt_audio_file=audio_file,
                    duration_sec=estimate_speech_seconds(blk.get("content") or "thu âm"),
                )
                self.queue.append(item)
                self._sort_queue()
                self._queue_changed.set()
            else:
                self.enqueue_text(
                    blk["content"],
                    priority=3,
                    source="script",
                    label=label,
                )

    def _maybe_trigger_paraphrase(self, product: dict[str, Any]) -> None:
        settings = self.db.get_settings()
        if self._paraphrase_inflight or not settings.get("auto_paraphrase"):
            return
        if not (settings.get("llm_api_key") or "").strip():
            return
        self._paraphrase_inflight = True
        cycle = int(self._stats.get("script_cycles") or 1)
        angle = _ANGLES[cycle % len(_ANGLES)]
        asyncio.create_task(self._run_paraphrase(product, angle))

    async def _run_paraphrase(self, product: dict[str, Any], angle: str) -> None:
        try:
            settings = self.db.get_settings()
            catalog = self.db.list_products()
            banned = self.db.list_banned_words(enabled_only=True)
            await self.log("INFO", "SCRIPT", f"Hết vòng kịch bản — đang tự viết mới theo góc '{angle}'...")
            blocks, usage, ms = await paraphrase_script_blocks(
                settings, product, catalog, banned, self._recent_questions, angle, count=12
            )
            self._record_llm_usage(usage, ms)
            self.db.replace_or_append_scripts(int(product["id"]), blocks, angle, replace=True)
            self._script_order = []
            self._script_cursor = 0
            await self.log("INFO", "TOKEN", f"Đã làm mới {len(blocks)} đoạn kịch bản ({ms:.0f} ms, ${usage['cost_usd']:.4f}).")
            await self.broadcast("scripts_updated", {"product_id": product["id"]})
        except Exception as e:
            await self.log("WARN", "SCRIPT", f"Không thể tự paraphrase kịch bản (giữ nguyên pool hiện tại): {e}")
        finally:
            self._paraphrase_inflight = False

    def _check_llm_budget(self, settings: dict[str, Any]) -> tuple[bool, str]:
        now = time.time()
        self._llm_call_timestamps = [t for t in self._llm_call_timestamps if now - t < 60.0]
        max_pm = int(settings.get("max_llm_calls_per_min") or 0)
        if max_pm > 0 and len(self._llm_call_timestamps) >= max_pm:
            return False, f"Chạm giới hạn {max_pm} lượt LLM/phút"
        max_cost = float(settings.get("max_session_cost_usd") or 0.0)
        if max_cost > 0 and float(self._stats.get("cost_usd") or 0.0) >= max_cost:
            return False, f"Chạm trần chi phí phiên (${max_cost:.2f})"
        return True, ""

    def _pick_guard_reply(
        self,
        guard: dict[str, Any],
        call_name: str,
        product: dict[str, Any] | None,
        settings: dict[str, Any],
    ) -> tuple[str, str]:
        cat = guard["category"]
        if cat == "ai_identity":
            tpl = settings.get("ai_identity_reply") or ""
            txt = render_guard_template(tpl, call_name, product, settings)
            return txt, txt
        if cat == "complaint":
            tpl = settings.get("complaint_reply") or ""
            txt = render_guard_template(tpl, call_name, product, settings)
            return txt, txt
        if cat == "contact_redirect":
            tpl = settings.get("contact_redirect_reply") or ""
            txt = render_guard_template(tpl, call_name, product, settings)
            return txt, txt
        if cat == "off_topic" and guard["action"] == "deflect":
            tpls = settings.get("off_topic_templates") or []
            if tpls:
                txt = render_guard_template(random.choice(tpls), call_name, product, settings)
                return txt, txt
        return "", ""

    # --- 4-Tier Comment / Event Pipeline ---
    def dry_run_comment(self, raw_nickname: str, raw_comment: str) -> dict[str, Any]:
        settings = self.db.get_settings()
        clean_nick = sanitize_nickname(raw_nickname)
        call_name = format_call_name(raw_nickname)
        if self.db.is_user_blocked(raw_nickname):
            return {
                "clean_nickname": clean_nick,
                "call_name": call_name,
                "tier": "GUARD_BLOCKED_USER",
                "guard_category": "blocked_user",
                "reason": "Người dùng nằm trong danh sách chặn",
                "priority": None,
                "faq_match": None,
                "faq_score": 0.0,
                "tokens_saved": True,
                "preview_spoken": "",
                "preview_text": "",
                "preview_tts": "",
            }
        noise, reason = is_noise_comment(raw_comment)
        if noise:
            return {
                "clean_nickname": clean_nick,
                "call_name": call_name,
                "tier": "T1_FILTERED",
                "guard_category": "noise",
                "reason": reason,
                "priority": None,
                "faq_match": None,
                "faq_score": 0.0,
                "tokens_saved": True,
                "preview_spoken": "",
                "preview_text": "",
                "preview_tts": "",
            }
        catalog = self.db.list_products()
        prod = self.db.get_pinned_product()
        guard = classify_comment_scope(raw_comment, settings, catalog)
        if guard["category"] != "in_scope":
            spoken, text_r = self._pick_guard_reply(guard, call_name, prod, settings)
            pron = self.db.list_pronunciations(enabled_only=True)
            return {
                "clean_nickname": clean_nick,
                "call_name": call_name,
                "tier": f"GUARD_{guard['category'].upper()}",
                "guard_category": guard["category"],
                "flag_cskh": guard["flag_cskh"],
                "reason": guard["reason"],
                "priority": 1 if spoken else None,
                "faq_match": None,
                "faq_score": 0.0,
                "tokens_saved": True,
                "preview_spoken": spoken,
                "preview_text": text_r,
                "preview_tts": normalize_for_tts(spoken, pron, bool(settings.get("auto_number_normalize", True))) if spoken else "",
            }
        faqs = self.db.list_faqs(enabled_only=True)
        threshold = float(settings.get("faq_threshold") or 0.62)
        faq, score = match_faq(raw_comment, faqs, threshold=threshold)
        prio = detect_priority(raw_comment)
        if faq:
            spoken = render_faq_template(faq["spoken_reply"], clean_nick, prod)
            text_r = render_faq_template(faq.get("text_reply") or spoken, clean_nick, prod)
            pron = self.db.list_pronunciations(enabled_only=True)
            return {
                "clean_nickname": clean_nick,
                "call_name": call_name,
                "tier": "T2_FAQ_CACHE",
                "guard_category": "in_scope",
                "reason": f"Khớp FAQ: {faq['title']}",
                "priority": min(prio, int(faq.get("priority", 1))),
                "faq_match": faq["title"],
                "faq_score": score,
                "tokens_saved": True,
                "preview_spoken": spoken,
                "preview_text": text_r,
                "preview_tts": normalize_for_tts(spoken, pron, bool(settings.get("auto_number_normalize", True))),
            }
        kb_hits = search_kb(raw_comment, self.db.list_kb_docs(enabled_only=True), top_k=int(settings.get("kb_top_k") or 3))
        return {
            "clean_nickname": clean_nick,
            "call_name": call_name,
            "tier": "T3_LLM_BATCH",
            "guard_category": "in_scope",
            "reason": f"Đúng phạm vi bán hàng (FAQ {score} < {threshold}) → gom batch gọi LLM" + (f" + {len(kb_hits)} đoạn Kho tri thức" if kb_hits else ""),
            "priority": prio,
            "faq_match": None,
            "faq_score": score,
            "kb_hits": [{"title": h["title"], "score": h["score"]} for h in kb_hits],
            "tokens_saved": False,
            "preview_spoken": "(Sẽ gom 1–4 bình luận và gọi LLM nhẹ trong đúng phạm vi bán hàng)",
            "preview_text": "",
            "preview_tts": "",
        }

    async def ingest_event(self, event: dict[str, Any]) -> dict[str, Any]:
        settings = self.db.get_settings()
        etype = event.get("event_type", "comment")
        raw_nick = str(event.get("nickname") or "Khách")
        clean_nick = sanitize_nickname(raw_nick)
        call_name = format_call_name(raw_nick)
        now = time.time()

        if etype == "join":
            entry = {
                "id": uuid.uuid4().hex[:10],
                "ts": now,
                "event_type": "join",
                "raw_nickname": raw_nick,
                "nickname": clean_nick,
                "comment": "đã vào phòng live",
                "tier": "JOIN",
                "reason": "",
                "priority": 2,
                "text_reply": "",
                "status": "ignored",
            }
            cd = float(settings.get("greet_cooldown_sec") or 30)
            if settings.get("greet_joiners") and self.state == "running" and (now - self._last_greet_ts) >= cd:
                self._last_greet_ts = now
                self._stats["joins_greeted"] += 1
                prod = self.db.get_pinned_product()
                pname = (prod.get("short_name") or prod.get("name")) if prod else "deal hôm nay"
                greetings = [
                    f"Chào {call_name} mới vào phòng live nha. Em đang lên ưu đãi {pname}, mình xem giỏ hàng góc trái nhé.",
                    f"Chào mừng {call_name} ghé chơi với em ạ. Cần tư vấn thêm gì mình cứ bình luận bên dưới em trả lời liền nha.",
                    f"Em chào {call_name} mới vào xem live nhé. Thả tim giúp em và xem thử mã {prod.get('cart_index', 1) if prod else 1} đang giảm sâu ạ.",
                ]
                self.enqueue_text(random.choice(greetings), priority=2, source="join", label=f"Chào {clean_nick}")
                entry["status"] = "queued"
            else:
                entry["reason"] = "cooldown"
            self._append_feed(entry)
            await self.broadcast("comment", entry)
            return entry

        if etype == "gift":
            gname = str(event.get("gift_name") or "quà")
            gcnt = int(event.get("gift_count") or 1)
            entry = {
                "id": uuid.uuid4().hex[:10],
                "ts": now,
                "event_type": "gift",
                "raw_nickname": raw_nick,
                "nickname": clean_nick,
                "comment": f"đã tặng {gcnt}x {gname}",
                "tier": "GIFT",
                "reason": "",
                "priority": 0,
                "text_reply": f"Cảm ơn {call_name} đã tặng {gcnt} {gname} nha!",
                "status": "queued",
            }
            if settings.get("thank_gifts"):
                self._stats["gifts_thanked"] += 1
                self.enqueue_text(
                    f"Ôi cảm ơn {call_name} đã tặng {gcnt} {gname} cho em nha, yêu quá trời luôn ạ!",
                    priority=0,
                    source="gift",
                    label=f"Cảm ơn {clean_nick}",
                )
            self._append_feed(entry)
            await self.broadcast("comment", entry)
            await self.broadcast_state()
            return entry

        # --- Comment ---
        raw_comment = str(event.get("comment") or "").strip()
        self._stats["comments_total"] += 1

        # Cleanup old dedup entries
        dedup_sec = float(settings.get("comment_dedup_sec") or 20)
        self._dedup_map = {k: t for k, t in self._dedup_map.items() if now - t < dedup_sec}
        dedup_key = f"{strip_diacritics(clean_nick).lower()}::{strip_diacritics(raw_comment).lower()}"

        noise, reason = is_noise_comment(raw_comment)
        if not noise and dedup_key in self._dedup_map:
            noise, reason = True, "trùng lặp"
        self._dedup_map[dedup_key] = now

        entry = {
            "id": uuid.uuid4().hex[:10],
            "ts": now,
            "event_type": "comment",
            "raw_nickname": raw_nick,
            "nickname": clean_nick,
            "comment": raw_comment,
            "tier": "T1",
            "guard_category": "noise" if noise else "",
            "flag_cskh": False,
            "reason": reason,
            "priority": 1,
            "faq_score": 0.0,
            "text_reply": "",
            "status": "filtered" if noise else "pending",
        }

        # Panic button: temporarily mute reading comments (still log/display)
        if settings.get("comments_muted"):
            entry.update({"tier": "GUARD", "guard_category": "muted", "reason": "Đang bật tạm khóa đọc bình luận", "status": "filtered"})
            self._append_feed(entry)
            await self.broadcast("comment", entry)
            await self.broadcast_state()
            return entry

        # Blocked user blacklist
        if self.db.is_user_blocked(raw_nick):
            self._stats["comments_guard"] = int(self._stats.get("comments_guard") or 0) + 1
            entry.update({"tier": "GUARD", "guard_category": "blocked_user", "reason": "Nick nằm trong danh sách chặn", "status": "filtered"})
            self._append_feed(entry)
            await self.broadcast("comment", entry)
            await self.broadcast_state()
            return entry

        if noise:
            self._stats["comments_t1_filtered"] += 1
            self._append_feed(entry)
            self._write_session_jsonl("comment_filtered", entry)
            await self.broadcast("comment", entry)
            await self.broadcast_state()
            return entry

        # Per-user anti-spam cooldown (skip for urgent P0 buying intent? still cap at half)
        user_key = strip_diacritics(clean_nick if clean_nick != "anh chị" else raw_nick).lower()
        user_cd = float(settings.get("user_cooldown_sec") or 0)
        if user_cd > 0 and user_key in self._user_last_reply and (now - self._user_last_reply[user_key]) < user_cd:
            self._stats["comments_t1_filtered"] += 1
            entry.update({"tier": "T1", "guard_category": "rate_limit", "reason": f"Giới hạn 1 câu / {int(user_cd)}s mỗi nick", "status": "filtered"})
            self._append_feed(entry)
            await self.broadcast("comment", entry)
            await self.broadcast_state()
            return entry

        # Layer 1 Scope Guard (0 token: sensitive, toxic, jailbreak, off-topic, ai_identity, complaint, contact_redirect)
        catalog = self.db.list_products()
        prod = self.db.get_pinned_product()
        guard = classify_comment_scope(raw_comment, settings, catalog)
        if guard["category"] != "in_scope":
            cat = guard["category"]
            self._stats["comments_guard"] = int(self._stats.get("comments_guard") or 0) + 1
            if cat == "off_topic":
                self._stats["comments_off_topic"] = int(self._stats.get("comments_off_topic") or 0) + 1
            if guard["flag_cskh"]:
                self._stats["comments_complaint"] = int(self._stats.get("comments_complaint") or 0) + 1

            spoken, text_r = self._pick_guard_reply(guard, call_name, prod, settings)
            should_speak = bool(spoken)
            if cat == "off_topic" and should_speak:
                ot_cd = float(settings.get("off_topic_cooldown_sec") or 45)
                if (now - self._last_off_topic_ts) < ot_cd:
                    should_speak = False
                    guard["reason"] += f" (bỏ qua đọc do cooldown {int(ot_cd)}s)"
                else:
                    self._last_off_topic_ts = now

            entry.update(
                {
                    "tier": "GUARD",
                    "guard_category": cat,
                    "flag_cskh": bool(guard["flag_cskh"]),
                    "reason": guard["reason"],
                    "text_reply": text_r if should_speak else "",
                    "status": "awaiting_approval" if (settings.get("moderation_mode") and cat == "complaint" and should_speak) else ("queued" if should_speak else "filtered"),
                }
            )
            if should_speak:
                self._user_last_reply[user_key] = now
                if entry["status"] == "awaiting_approval":
                    self._pending_moderation[entry["id"]] = {
                        "entry_id": entry["id"],
                        "raw_nickname": raw_nick,
                        "nickname": clean_nick,
                        "call_name": call_name,
                        "comment": raw_comment,
                        "priority": 1,
                        "ts": now,
                        "preset_spoken": spoken,
                        "preset_text": text_r,
                    }
                else:
                    self.enqueue_text(
                        spoken,
                        priority=2 if cat == "off_topic" else 1,
                        source="guard",
                        label=f"Phạm vi • {cat}",
                        reply_to_nickname=clean_nick if cat != "toxic" else "",
                        reply_to_comment="" if cat in ("toxic", "sensitive", "jailbreak", "complaint") else raw_comment,
                        comment_ts=now,
                    )
            self._append_feed(entry)
            self._write_session_jsonl(f"comment_guard_{cat}", entry)
            await self.log("WARN" if guard["flag_cskh"] else "INFO", "GUARD", f"[{cat.upper()} 0đ] @{clean_nick}: '{raw_comment}' → {guard['reason']}")
            if settings.get("reply_webhook_url") and (guard["flag_cskh"] or (should_speak and text_r)):
                asyncio.create_task(
                    send_reply_webhook(
                        settings["reply_webhook_url"],
                        {"nickname": clean_nick, "raw_nickname": raw_nick, "comment": raw_comment, "reply": text_r, "tier": "GUARD", "category": cat, "flag_cskh": guard["flag_cskh"]},
                    )
                )
            await self.broadcast("comment", entry)
            await self.broadcast_state()
            return entry

        self._recent_questions.append(raw_comment)
        if len(self._recent_questions) > 30:
            self._recent_questions = self._recent_questions[-30:]

        # Tier 2: FAQ local cache
        faqs = self.db.list_faqs(enabled_only=True)
        threshold = float(settings.get("faq_threshold") or 0.62)
        faq, score = match_faq(raw_comment, faqs, threshold=threshold)
        entry["faq_score"] = score
        prio = detect_priority(raw_comment)
        entry["priority"] = prio

        if faq:
            self._stats["comments_t2_faq"] += 1
            self._user_last_reply[user_key] = now
            self.db.increment_faq_hit(int(faq["id"]))
            prod = self.db.get_pinned_product()
            spoken = render_faq_template(faq["spoken_reply"], clean_nick, prod)
            text_r = render_faq_template(faq.get("text_reply") or spoken, clean_nick, prod)
            banned = self.db.list_banned_words(enabled_only=True)
            text_r, _, _ = apply_banned_words(text_r, banned)
            eff_prio = min(prio, int(faq.get("priority", 1)))
            entry.update(
                {
                    "tier": "T2",
                    "reason": faq["title"],
                    "priority": eff_prio,
                    "text_reply": text_r,
                    "status": "queued",
                }
            )
            self.enqueue_text(
                spoken,
                priority=eff_prio,
                source="faq",
                label=f"FAQ • {faq['title']}",
                reply_to_nickname=clean_nick,
                reply_to_comment=raw_comment,
                comment_ts=now,
            )
            self._append_feed(entry)
            self._write_session_jsonl("comment_faq", entry)
            await self.log("INFO", "PIPELINE", f"[T2 FAQ 0đ] @{clean_nick}: '{raw_comment}' → {faq['title']} ({score})")
            if settings.get("reply_webhook_url"):
                asyncio.create_task(
                    send_reply_webhook(
                        settings["reply_webhook_url"],
                        {"nickname": clean_nick, "raw_nickname": raw_nick, "comment": raw_comment, "reply": text_r, "tier": "T2"},
                    )
                )
            await self.broadcast("comment", entry)
            await self.broadcast_state()
            return entry

        # Tier 3: Queue for moderation or LLM batching
        budget_ok, budget_reason = self._check_llm_budget(settings)
        if not budget_ok:
            self._stats["comments_guard"] = int(self._stats.get("comments_guard") or 0) + 1
            entry.update({"tier": "GUARD", "guard_category": "budget_cap", "reason": f"{budget_reason} → tạm chỉ dùng FAQ 0đ", "status": "filtered"})
            self._append_feed(entry)
            await self.log("WARN", "TOKEN", f"[BUDGET CAP] {budget_reason} — bỏ qua câu gọi LLM.")
            await self.broadcast("comment", entry)
            await self.broadcast_state()
            return entry

        self._user_last_reply[user_key] = now
        entry["tier"] = "T3"
        payload = {
            "entry_id": entry["id"],
            "raw_nickname": raw_nick,
            "nickname": clean_nick,
            "call_name": call_name,
            "comment": raw_comment,
            "priority": prio,
            "ts": now,
        }
        if settings.get("moderation_mode"):
            entry["reason"] = "Chờ duyệt trước khi AI trả lời"
            entry["status"] = "awaiting_approval"
            self._pending_moderation[entry["id"]] = payload
            self._append_feed(entry)
            await self.broadcast("comment", entry)
            await self.broadcast_state()
            return entry

        entry["reason"] = "Đang gom batch LLM"
        entry["status"] = "batching"
        self._append_feed(entry)
        if not self._batch_buffer:
            self._batch_started_at = now
        self._batch_buffer.append(payload)
        # If engine is idle, still process single batch for immediate testing
        if self.state == "idle":
            asyncio.create_task(self._flush_batch())
        await self.broadcast("comment", entry)
        await self.broadcast_state()
        return entry

    def _append_feed(self, entry: dict[str, Any]) -> None:
        self.comment_feed.insert(0, entry)
        if len(self.comment_feed) > 150:
            self.comment_feed = self.comment_feed[:150]

    def _update_feed_item(self, entry_id: str, **patch: Any) -> dict[str, Any] | None:
        for item in self.comment_feed:
            if item["id"] == entry_id:
                item.update(patch)
                return item
        return None

    async def manual_reply(self, nickname: str, comment: str, reply_text: str, interrupt: bool = False) -> None:
        clean_nick = sanitize_nickname(nickname)
        self.enqueue_text(
            reply_text,
            priority=0,
            source="manual",
            label=f"Trả lời @{clean_nick}",
            reply_to_nickname=clean_nick,
            reply_to_comment=comment,
            comment_ts=time.time(),
        )
        if interrupt and self.active_item:
            await self.skip_current()
        settings = self.db.get_settings()
        if settings.get("reply_webhook_url"):
            asyncio.create_task(
                send_reply_webhook(
                    settings["reply_webhook_url"],
                    {"nickname": clean_nick, "comment": comment, "reply": reply_text, "tier": "MANUAL"},
                )
            )
        await self.broadcast_state()

    async def moderate_comment(self, entry_id: str, action: str) -> dict[str, Any] | None:
        item = self._pending_moderation.pop(entry_id, None)
        if not item:
            return None
        if action == "reject":
            upd = self._update_feed_item(entry_id, status="filtered", reason="Đã bỏ qua khi duyệt")
            if upd:
                await self.broadcast("comment_update", upd)
            await self.broadcast_state()
            return upd
        # Approve
        if item.get("preset_spoken"):
            self.enqueue_text(
                item["preset_spoken"],
                priority=item["priority"],
                source="guard",
                label=f"Đã duyệt • @{item['nickname']}",
                reply_to_nickname=item["nickname"],
                reply_to_comment="",
                comment_ts=time.time(),
            )
            upd = self._update_feed_item(entry_id, status="queued", reason="Đã duyệt phát câu xoa dịu")
            if upd:
                await self.broadcast("comment_update", upd)
        else:
            item["ts"] = time.time()
            if not self._batch_buffer:
                self._batch_started_at = item["ts"]
            self._batch_buffer.append(item)
            upd = self._update_feed_item(entry_id, status="batching", reason="Đã duyệt → gửi LLM")
            if upd:
                await self.broadcast("comment_update", upd)
            if self.state == "idle":
                asyncio.create_task(self._flush_batch())
        await self.broadcast_state()
        return upd

    def _record_llm_usage(self, usage: dict[str, Any], ms: float) -> None:
        self._llm_call_timestamps.append(time.time())
        self._stats["llm_calls"] += 1
        self._stats["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        self._stats["cached_tokens"] += int(usage.get("cached_tokens") or 0)
        self._stats["completion_tokens"] += int(usage.get("completion_tokens") or 0)
        self._stats["cost_usd"] = round(float(self._stats["cost_usd"]) + float(usage.get("cost_usd") or 0.0), 6)
        self._llm_samples.append(ms)
        self._llm_samples = self._llm_samples[-20:]
        self._stats["avg_llm_ms"] = round(sum(self._llm_samples) / len(self._llm_samples), 1)
        self.db.save_stats(self._stats)

    # --- Background Workers ---
    async def _batcher_loop(self) -> None:
        while self.state != "idle":
            try:
                if self._batch_buffer:
                    settings = self.db.get_settings()
                    win = float(settings.get("batch_window_sec") or 2.5)
                    max_sz = int(settings.get("max_batch_size") or 4)
                    has_p0 = any(x["priority"] == 0 for x in self._batch_buffer)
                    elapsed = time.time() - self._batch_started_at
                    if len(self._batch_buffer) >= max_sz or elapsed >= win or (has_p0 and elapsed >= 0.8):
                        await self._flush_batch()
                await asyncio.sleep(0.25)
            except asyncio.CancelledError:
                break
            except Exception as e:
                await self.log("ERROR", "BATCHER", str(e))
                await asyncio.sleep(0.5)

    async def _flush_batch(self) -> None:
        if not self._batch_buffer:
            return
        settings = self.db.get_settings()
        max_sz = int(settings.get("max_batch_size") or 4)
        stale_sec = float(settings.get("comment_stale_sec") or 35)
        now = time.time()
        raw_batch = self._batch_buffer[:max_sz]
        self._batch_buffer = self._batch_buffer[max_sz:]
        self._batch_started_at = now if self._batch_buffer else 0.0

        fresh: list[dict[str, Any]] = []
        for item in raw_batch:
            if now - item["ts"] > stale_sec:
                upd = self._update_feed_item(item["entry_id"], status="stale", reason="Quá cũ (>35s)")
                if upd:
                    await self.broadcast("comment_update", upd)
            else:
                fresh.append(item)
        if not fresh:
            return

        self._stats["comments_t3_llm"] += len(fresh)
        llm_input = [{"nickname": x["nickname"], "comment": x["comment"]} for x in fresh]
        prod = self.db.get_pinned_product()
        catalog = self.db.list_products()
        banned = self.db.list_banned_words(enabled_only=True)
        prio = min(x["priority"] for x in fresh)

        spoken = ""
        reply_map: dict[str, str] = {}
        out_of_scope = False
        kb_query = " ".join(x["comment"] for x in fresh)
        kb_docs = self.db.list_kb_docs(enabled_only=True)
        kb_snippets = search_kb(kb_query, kb_docs, top_k=int(settings.get("kb_top_k") or 3)) if kb_docs else []
        try:
            spoken, replies, out_of_scope, usage, ms = await reply_comment_batch(
                settings, prod, catalog, banned, llm_input, kb_snippets=kb_snippets
            )
            self._record_llm_usage(usage, ms)
            for r in replies:
                reply_map[sanitize_nickname(r["nickname"]).lower()] = r["text"]
            kb_tag = f" | KB:{len(kb_snippets)}" if kb_snippets else ""
            await self.log(
                "INFO",
                "TOKEN",
                f"[T3 LLM] Gộp {len(fresh)} cmt{kb_tag} | {usage['prompt_tokens']} in ({usage['cached_tokens']} hit) / {usage['completion_tokens']} out | {ms:.0f} ms | ${usage['cost_usd']:.5f}"
                + (" | ngoài phạm vi" if out_of_scope else ""),
            )
            source = "llm"
        except Exception as e:
            # Fail-safe fallback: never drop customer or crash live
            names = ", ".join(x["call_name"] for x in fresh[:2])
            cart = prod.get("cart_index", 1) if prod else 1
            spoken = f"Dạ cảm ơn {names} đã quan tâm ạ. Mình bấm giúp em vào giỏ hàng góc trái mã số {cart} để xem chi tiết ưu đãi mới nhất nhé."
            source = "fallback"
            await self.log("WARN", "LLM", f"Fallback trả lời (không có API key hoặc lỗi): {e}")

        # Post-LLM guard
        if spoken:
            cleaned_spoken, _, blocked = apply_banned_words(spoken, banned)
            if blocked or not cleaned_spoken:
                cart = prod.get("cart_index", 1) if prod else 1
                spoken = f"Dạ cảm ơn anh chị đã quan tâm, mình bấm giỏ hàng mã số {cart} hoặc nhắn tin trực tiếp cho shop để được hỗ trợ nhé."
            else:
                spoken = cleaned_spoken

        if out_of_scope and settings.get("off_topic_action") == "ignore":
            for x in fresh:
                upd = self._update_feed_item(x["entry_id"], tier="GUARD", guard_category="off_topic", status="filtered", reason="LLM đánh giá ngoài phạm vi bán hàng → bỏ qua")
                if upd:
                    await self.broadcast("comment_update", upd)
            await self.broadcast_state()
            return

        primary = fresh[0]
        self.enqueue_text(
            spoken,
            priority=prio,
            source=source,
            label=f"{'LLM' if source == 'llm' else 'Fallback'} ({len(fresh)} cmt)",
            reply_to_nickname=primary["nickname"],
            reply_to_comment=primary["comment"],
            comment_ts=primary["ts"],
        )

        for x in fresh:
            txt_r = reply_map.get(x["nickname"].lower()) or f"Dạ {x['call_name']} em vừa trả lời trên live, mình xem thêm giỏ hàng nhé!"
            txt_r, _, _ = apply_banned_words(txt_r, banned)
            upd = self._update_feed_item(
                x["entry_id"],
                status="queued",
                reason="Đã sinh bằng LLM" if source == "llm" else "Fallback (chưa có API key/lỗi)",
                text_reply=txt_r,
            )
            if upd:
                self._write_session_jsonl("comment_llm", upd)
                await self.broadcast("comment_update", upd)
            if settings.get("reply_webhook_url"):
                asyncio.create_task(
                    send_reply_webhook(
                        settings["reply_webhook_url"],
                        {"nickname": x["nickname"], "raw_nickname": x["raw_nickname"], "comment": x["comment"], "reply": txt_r, "tier": "T3"},
                    )
                )
        await self.broadcast_state()

    async def _scheduler_loop(self) -> None:
        while self.state != "idle":
            try:
                if self.state == "running":
                    now = time.time()
                    settings = self.db.get_settings()
                    # 1. Scheduled announcements (only fire after session ran at least interval or half interval)
                    for ann in self.db.list_announcements(enabled_only=True):
                        interval_s = max(60, int(ann.get("interval_min") or 10) * 60)
                        last = max(float(ann.get("last_fired_at") or 0.0), self.started_at)
                        if now - last >= interval_s:
                            self.db.mark_announcement_fired(int(ann["id"]), now)
                            self.enqueue_text(
                                ann["content"],
                                priority=int(ann.get("priority") or 2),
                                source="announce",
                                label=f"Nhắc định kỳ • {ann['title']}",
                            )
                            await self.log("INFO", "SCHEDULE", f"Chèn câu nhắc định kỳ: {ann['title']}")
                            await self.broadcast_state()

                    # 2. Auto-rotate pinned products
                    if settings.get("auto_rotate_products"):
                        rot_s = max(60, int(settings.get("auto_rotate_min") or 15) * 60)
                        if now - self._last_rotate_ts >= rot_s:
                            self._last_rotate_ts = now
                            prods = self.db.list_products()
                            if len(prods) >= 2:
                                cur = self.db.get_pinned_product()
                                cur_id = cur["id"] if cur else None
                                ordered = sorted(prods, key=lambda p: (int(p.get("cart_index") or 1), int(p["id"])))
                                idx = next((i for i, p in enumerate(ordered) if p["id"] == cur_id), 0)
                                nxt = ordered[(idx + 1) % len(ordered)]
                                self.db.pin_product(int(nxt["id"]))
                                self._refill_script_queue(force_reset=True)
                                await self.log("INFO", "PRODUCT", f"Tự chuyển sản phẩm ghim sang mã #{nxt['cart_index']}: {nxt.get('short_name') or nxt['name']}")
                                await self.broadcast_state()
                await asyncio.sleep(10.0)
            except asyncio.CancelledError:
                break
            except Exception as e:
                await self.log("ERROR", "SCHEDULER", str(e))
                await asyncio.sleep(10.0)

    async def _prefetch_loop(self) -> None:
        while self.state != "idle":
            try:
                settings = self.db.get_settings()
                depth = max(1, min(6, int(settings.get("prefetch_depth") or 3)))
                # Always keep script pool topped up
                if self.state == "running":
                    self._refill_script_queue()
                target: QueueItem | None = None
                for item in self.queue[:depth]:
                    if item.tts_status == "pending":
                        target = item
                        break
                if target:
                    await self._synthesize_item(target, settings)
                else:
                    self._queue_changed.clear()
                    try:
                        await asyncio.wait_for(self._queue_changed.wait(), timeout=0.35)
                    except asyncio.TimeoutError:
                        pass
            except asyncio.CancelledError:
                break
            except Exception as e:
                await self.log("ERROR", "PREFETCH", str(e))
                await asyncio.sleep(0.3)

    async def _synthesize_item(self, item: QueueItem, settings: dict[str, Any]) -> None:
        item.tts_error = ""
        item.tts_status = "generating"
        await self.broadcast_state()
        try:
            import wave
            for attempt in range(2):
                try:
                    if item.prebuilt_audio_file:
                        res = await asyncio.wait_for(
                            prepare_script_audio(item.prebuilt_audio_file, settings, use_cache=attempt == 0), 20
                        )
                    else:
                        res = await asyncio.wait_for(
                            synthesize_speech(item.tts_text, settings, use_cache=attempt == 0), 15
                        )
                    with wave.open(str(res["audio_path"]), "rb") as wav:
                        frames = wav.getnframes()
                        wav.setpos(frames - 1)
                        if not wav.readframes(1):
                            raise ValueError("WAV bị thiếu dữ liệu")
                    break
                except Exception:
                    if attempt:
                        raise
                    await asyncio.sleep(0.25)
            item.audio_path = res["audio_path"]
            item.audio_url = res["url"]
            item.duration_sec = res["duration_sec"]
            item.tts_cached = res["cached"]
            item.tts_ms = res["latency_ms"]
            item.tts_status = "ready"
            self._stats["tts_calls"] += 1
            if res["cached"]:
                self._stats["tts_cache_hits"] += 1
            else:
                self._tts_samples.append(res["latency_ms"])
                self._tts_samples = self._tts_samples[-20:]
                self._stats["avg_tts_ms"] = round(sum(self._tts_samples) / len(self._tts_samples), 1)
        except Exception as e:
            item.tts_error = str(e) or type(e).__name__
            item.tts_status = "failed"
            await self.log("ERROR", "TTS", item.tts_error)
        await self.broadcast_state()

    async def _playback_loop(self) -> None:
        while self.state != "idle":
            try:
                if self.state == "paused":
                    await asyncio.sleep(0.25)
                    continue
                self._refill_script_queue()
                if not self.queue:
                    await asyncio.sleep(0.3)
                    continue

                settings = self.db.get_settings()
                if settings.get("avatar_mode") == "livetalking" and not self.livetalking.stage_ready:
                    await self.broadcast_state()
                    await asyncio.sleep(1)
                    continue
                # Preserve priority and FIFO within each utterance. Only prefetch owns synthesis.
                item = self.queue[0]
                if item.tts_status == "failed":
                    raise RuntimeError("TTS lỗi sau hai lần thử. Kiểm tra giọng rồi nhấn tiếp tục.")
                if item.tts_status != "ready":
                    await asyncio.sleep(0.04)
                    continue
                if not item.audio_path or not item.audio_path.is_file():
                    item.tts_status = "pending"
                    self._queue_changed.set()
                    continue
                self.queue.pop(0)
                item.started_at = time.time()
                self.active_item = item
                self._interrupt_event.clear()
                self._chunk_done_event.clear()
                self._queue_changed.set()

                if item.comment_ts > 0:
                    lat = round(max(0.1, item.started_at - item.comment_ts), 2)
                    self._latency_samples.append(lat)
                    self._latency_samples = self._latency_samples[-20:]
                    self._stats["avg_reply_latency_sec"] = round(
                        sum(self._latency_samples) / len(self._latency_samples), 2
                    )

                self._write_session_jsonl("speak_start", item.to_dict())
                await self.broadcast("chunk_start", item.to_dict())
                await self.broadcast_state()

                dur = max(1.0, item.duration_sec or estimate_speech_seconds(item.display_text))
                avatar_mode = settings.get("avatar_mode", "browser_demo")
                if avatar_mode == "livetalking":
                    await self._play_via_livetalking(item, settings, dur)
                else:
                    try:
                        await asyncio.wait_for(self._chunk_done_event.wait(), timeout=dur + 0.6)
                    except asyncio.TimeoutError:
                        pass

                if not self._interrupt_event.is_set():
                    self._stats["chunks_spoken"] += 1
                self.active_item = None
                await self.broadcast("chunk_end", {"id": item.id})
                if self._stats["chunks_spoken"] % 10 == 0:
                    self.db.save_stats(self._stats)

                gap = max(0.0, min(1.0, float(settings.get("sentence_gap_ms", 200)) / 1000.0))
                if not self._interrupt_event.is_set() and self.state == "running":
                    await asyncio.sleep(gap)
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.playback_error = str(e) or type(e).__name__
                self.state = "paused"
                if self.active_item:
                    self.queue.insert(0, self.active_item)
                    self.active_item = None
                await self.log("ERROR", "PLAYBACK", self.playback_error)
                await self.broadcast_state()

    async def _play_via_livetalking(self, item: QueueItem, settings: dict[str, Any], dur: float) -> None:
        base_url = settings.get("livetalking_url", "http://127.0.0.1:8010")
        drive_mode = settings.get("livetalking_drive_mode", "humanaudio")
        lt = self.livetalking
        sid = lt.sessionid
        if drive_mode == "human_echo":
            await lt.send_text(base_url, item.tts_text, sessionid=sid)
        else:
            await lt.send_audio(base_url, item.audio_path, sessionid=sid)
        start = time.monotonic()
        seen = False
        while not self._interrupt_event.is_set():
            await asyncio.sleep(0.1)
            if not lt.stage_ready or sid != lt.sessionid:
                raise RuntimeError("Mất phiên phát. Kiểm tra OBS rồi tiếp tục.")
            speaking = await lt.is_speaking(base_url, sid)
            elapsed = time.monotonic() - start
            if speaking is True:
                seen = True
            elif speaking is False and seen and elapsed >= min(0.5, dur / 2):
                return
            if elapsed > dur + 6:
                raise RuntimeError("Chưa xác nhận kết thúc lời thoại. Kiểm tra LiveTalking.")

    def preflight_checks(self, settings: dict[str, Any]) -> list[dict[str, Any]]:
        import shutil
        from .media_service import list_voices

        checks = []
        ov = settings.get("overlay") or {}
        checks.append({
            "key": "ai_badge",
            "label": "Nhãn minh bạch AI Host",
            "ok": bool(ov.get("show_ai_badge", True)),
            "level": "ok" if ov.get("show_ai_badge", True) else "warn",
            "hint": "Nên bật để tuân thủ chính sách TikTok Shop",
        })
        checks.append({
            "key": "scope",
            "label": f"Khóa phạm vi bán hàng ({settings.get('scope_mode', 'balanced')})",
            "ok": True,
            "level": "ok",
            "hint": "Tự chặn hỏi linh tinh, jailbreak, từ nhạy cảm",
        })
        has_key = bool((settings.get("llm_api_key") or "").strip()) or settings.get("llm_provider") == "custom"
        checks.append({
            "key": "llm",
            "label": "API Key LLM (trả lời câu ngoài FAQ)",
            "ok": has_key,
            "level": "ok" if has_key else "warn",
            "hint": "Nếu chưa có, hệ thống vẫn chạy FAQ 0đ + fallback",
        })
        tts_eng = settings.get("tts_engine", "edge_tts")
        checks.append({
            "key": "tts",
            "label": f"Giọng nói ({tts_eng})",
            "ok": tts_eng != "mock",
            "level": "ok" if tts_eng != "mock" else "warn",
            "hint": "Chế độ mock chỉ tạo tiếng im lặng để test",
        })
        if settings.get("avatar_mode") == "livetalking":
            checks.append({
                "key": "stage",
                "label": "Đầu ra LiveTalking (/stage trong OBS)",
                "ok": self.livetalking.stage_ready,
                "level": "ok" if self.livetalking.stage_ready else "error",
                "hint": "Mở Browser Source /stage trong OBS trước khi chạy MC",
            })
        else:
            has_vid = bool(settings.get("active_media_files"))
            checks.append({
                "key": "media",
                "label": "Video nền Demo",
                "ok": has_vid,
                "level": "ok" if has_vid else "warn",
                "hint": "Tải video 3–5 phút ở tab Avatar & Giọng",
            })
        checks.append({
            "key": "ffmpeg",
            "label": "FFmpeg chuẩn hóa âm thanh",
            "ok": shutil.which("ffmpeg") is not None,
            "level": "ok" if shutil.which("ffmpeg") is not None else "error",
            "hint": "Cần để fade 12ms & chuẩn hóa -14 LUFS",
        })
        return checks

    def computed_stats(self) -> dict[str, Any]:
        s = dict(self._stats)
        s.setdefault("comments_guard", 0)
        s.setdefault("comments_off_topic", 0)
        s.setdefault("comments_complaint", 0)
        total_c = int(s["comments_total"])
        saved_c = int(s["comments_t1_filtered"]) + int(s["comments_guard"]) + int(s["comments_t2_faq"])
        s["zero_token_pct"] = round((saved_c / total_c) * 100, 1) if total_c else 0.0
        # Naive baseline: flagship GPT-5 ($1.25/1M in, $10/1M out), ~5000 in + 100 out per comment, plus ~5000 in + 50 out per 5 spoken script chunks
        naive_in = total_c * 5000 + (int(s["chunks_spoken"]) // 5) * 5000
        naive_out = total_c * 100 + int(s["chunks_spoken"]) * 18
        naive_usd = (naive_in / 1_000_000) * 1.25 + (naive_out / 1_000_000) * 10.0
        s["naive_cost_usd"] = round(naive_usd, 4)
        s["cost_vnd"] = int(round(float(s["cost_usd"]) * VND_PER_USD))
        s["naive_cost_vnd"] = int(round(naive_usd * VND_PER_USD))
        s["money_saved_pct"] = round(max(0.0, (1 - float(s["cost_usd"]) / naive_usd) * 100), 1) if naive_usd > 0 else 0.0
        s["deepseek_is_peak"] = is_deepseek_peak_now()
        pt = int(s["prompt_tokens"])
        s["prompt_cache_hit_pct"] = round((int(s["cached_tokens"]) / pt) * 100, 1) if pt else 0.0
        return s

    def snapshot(self) -> dict[str, Any]:
        settings = self.db.get_settings()
        return {
            "state": self.state,
            "started_at": self.started_at,
            "uptime_sec": int(time.time() - self.started_at) if self.state != "idle" and self.started_at else 0,
            "active_item": self.active_item.to_dict() if self.active_item else None,
            "queue": [q.to_dict() for q in self.queue[:25]],
            "queue_total": len(self.queue),
            "playback_error": self.playback_error if self.state == "paused" else "",
            "ready_sec": round(sum(q.duration_sec for q in self.queue if q.tts_status == "ready"), 1),
            "stage_ready": self.livetalking.stage_ready,
            "pending_moderation_count": len(self._pending_moderation),
            "comments_muted": bool(settings.get("comments_muted", False)),
            "moderation_mode": bool(settings.get("moderation_mode", False)),
            "scope_mode": settings.get("scope_mode", "balanced"),
            "budget_ok": self._check_llm_budget(settings)[0],
            "budget_note": self._check_llm_budget(settings)[1],
            "current_audiotype": self.livetalking.current_audiotype,
            "lt_recording": self.livetalking.recording,
            "preflight": self.preflight_checks(settings),
            "batch_pending": len(self._batch_buffer),
            "paraphrase_inflight": self._paraphrase_inflight,
            "pinned_product": self.db.get_pinned_product(),
            "overlay": settings.get("overlay", {}),
            "avatar_mode": settings.get("avatar_mode", "browser_demo"),
            "active_media_files": settings.get("active_media_files", []),
            "bg_music_file": settings.get("bg_music_file", ""),
            "bg_music_volume": settings.get("bg_music_volume", 0.04),
            "connections": {
                "livetalking": {
                    "connected": self.livetalking.connected,
                    "sessionid": self.livetalking.sessionid,
                    "url": settings.get("livetalking_url", ""),
                    "mode": settings.get("avatar_mode", "browser_demo"),
                },
                "obs": self.obs.status_dict(),
                "tiktok": self.tiktok.status_dict(),
                "tts_engine": settings.get("tts_engine", "edge_tts"),
                "llm_provider": settings.get("llm_provider", "deepseek"),
                "llm_has_key": bool((settings.get("llm_api_key") or "").strip()),
            },
            "stats": self.computed_stats(),
        }
