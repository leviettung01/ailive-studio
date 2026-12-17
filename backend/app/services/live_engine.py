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
from .tts_service import cleanup_audio_cache, synthesize_speech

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
    source: str  # script | faq | llm | manual | join | gift | fallback
    display_text: str
    tts_text: str
    label: str = ""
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
        self._last_greet_ts: float = 0.0
        self._batch_buffer: list[dict[str, Any]] = []
        self._batch_started_at: float = 0.0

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
        if self.state == "paused":
            self.state = "running"
            await self.log("INFO", "ENGINE", "Tiếp tục phiên live.")
            await self.broadcast_state()
            return self.snapshot()

        self.state = "running"
        self.started_at = time.time()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self._session_log_path = LOGS_DIR / f"session_{stamp}.jsonl"
        self._interrupt_event.clear()
        self._chunk_done_event.clear()
        self._refill_script_queue(force_reset=False)

        self._tasks = [
            asyncio.create_task(self._prefetch_loop(), name="prefetch"),
            asyncio.create_task(self._batcher_loop(), name="batcher"),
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
        self.queue = [x for x in self.queue if x.source != "script"]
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
            self.queue = [x for x in self.queue if x.source != "script"]

        p3_count = sum(1 for x in self.queue if x.source == "script")
        if p3_count >= 5:
            return

        blocks = self.db.list_scripts(product_id=pid, enabled_only=True)
        if not blocks:
            # Safety fallback: generate offline blocks if product has none
            gen = generate_offline_script_blocks(product, count=8, angle="tổng quan")
            blocks = self.db.replace_or_append_scripts(pid, gen, "tổng quan", replace=False)

        block_map = {int(b["id"]): b for b in blocks}
        while sum(1 for x in self.queue if x.source == "script") < 6:
            if not self._script_order or self._script_cursor >= len(self._script_order):
                if self._script_order:
                    self._stats["script_cycles"] += 1
                    self.db.save_stats(self._stats)
                    self._maybe_trigger_paraphrase(product)
                ids = [int(b["id"]) for b in blocks]
                if self._stats["script_cycles"] > 0 and len(ids) > 2:
                    random.shuffle(ids)
                self._script_order = ids
                self._script_cursor = 0

            bid = self._script_order[self._script_cursor]
            self._script_cursor += 1
            blk = block_map.get(bid)
            if not blk:
                continue
            self.enqueue_text(
                blk["content"],
                priority=3,
                source="script",
                label=f"{blk.get('category', 'Kịch bản')} • {blk.get('title', '')}".strip(" •"),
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

    # --- 4-Tier Comment / Event Pipeline ---
    def dry_run_comment(self, raw_nickname: str, raw_comment: str) -> dict[str, Any]:
        settings = self.db.get_settings()
        clean_nick = sanitize_nickname(raw_nickname)
        call_name = format_call_name(raw_nickname)
        noise, reason = is_noise_comment(raw_comment)
        if noise:
            return {
                "clean_nickname": clean_nick,
                "call_name": call_name,
                "tier": "T1_FILTERED",
                "reason": reason,
                "priority": None,
                "faq_match": None,
                "faq_score": 0.0,
                "tokens_saved": True,
                "preview_spoken": "",
                "preview_text": "",
                "preview_tts": "",
            }
        faqs = self.db.list_faqs(enabled_only=True)
        threshold = float(settings.get("faq_threshold") or 0.62)
        faq, score = match_faq(raw_comment, faqs, threshold=threshold)
        prio = detect_priority(raw_comment)
        if faq:
            prod = self.db.get_pinned_product()
            spoken = render_faq_template(faq["spoken_reply"], clean_nick, prod)
            text_r = render_faq_template(faq.get("text_reply") or spoken, clean_nick, prod)
            pron = self.db.list_pronunciations(enabled_only=True)
            return {
                "clean_nickname": clean_nick,
                "call_name": call_name,
                "tier": "T2_FAQ_CACHE",
                "reason": f"Khớp FAQ: {faq['title']}",
                "priority": min(prio, int(faq.get("priority", 1))),
                "faq_match": faq["title"],
                "faq_score": score,
                "tokens_saved": True,
                "preview_spoken": spoken,
                "preview_text": text_r,
                "preview_tts": normalize_for_tts(spoken, pron, bool(settings.get("auto_number_normalize", True))),
            }
        return {
            "clean_nickname": clean_nick,
            "call_name": call_name,
            "tier": "T3_LLM_BATCH",
            "reason": f"Không khớp FAQ (score cao nhất {score} < {threshold}) → gom batch gọi LLM",
            "priority": prio,
            "faq_match": None,
            "faq_score": score,
            "tokens_saved": False,
            "preview_spoken": "(Sẽ gom 1–4 comment và gọi LLM nhẹ với Prompt Caching)",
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
            "reason": reason,
            "priority": 1,
            "faq_score": 0.0,
            "text_reply": "",
            "status": "filtered" if noise else "pending",
        }

        if noise:
            self._stats["comments_t1_filtered"] += 1
            self._append_feed(entry)
            self._write_session_jsonl("comment_filtered", entry)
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

        # Tier 3: Queue for LLM batching
        entry["tier"] = "T3"
        entry["reason"] = "Đang gom batch LLM"
        entry["status"] = "batching"
        self._append_feed(entry)
        if not self._batch_buffer:
            self._batch_started_at = now
        self._batch_buffer.append(
            {
                "entry_id": entry["id"],
                "raw_nickname": raw_nick,
                "nickname": clean_nick,
                "call_name": call_name,
                "comment": raw_comment,
                "priority": prio,
                "ts": now,
            }
        )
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

    def _record_llm_usage(self, usage: dict[str, Any], ms: float) -> None:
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
        try:
            spoken, replies, usage, ms = await reply_comment_batch(settings, prod, catalog, banned, llm_input)
            self._record_llm_usage(usage, ms)
            for r in replies:
                reply_map[sanitize_nickname(r["nickname"]).lower()] = r["text"]
            await self.log(
                "INFO",
                "TOKEN",
                f"[T3 LLM] Gộp {len(fresh)} cmt | {usage['prompt_tokens']} in ({usage['cached_tokens']} hit) / {usage['completion_tokens']} out | {ms:.0f} ms | ${usage['cost_usd']:.5f}",
            )
            source = "llm"
        except Exception as e:
            # Fail-safe fallback: never drop customer or crash live
            names = ", ".join(x["call_name"] for x in fresh[:2])
            cart = prod.get("cart_index", 1) if prod else 1
            spoken = f"Dạ cảm ơn {names} đã quan tâm ạ. Mình bấm giúp em vào giỏ hàng góc trái mã số {cart} để xem chi tiết ưu đãi mới nhất nhé."
            source = "fallback"
            await self.log("WARN", "LLM", f"Fallback trả lời (không có API key hoặc lỗi): {e}")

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
        item.tts_status = "generating"
        await self.broadcast_state()
        try:
            res = await synthesize_speech(item.tts_text, settings)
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
            # Fail-safe fallback to silent WAV so playback NEVER freezes
            item.tts_error = str(e)
            await self.log("WARN", "TTS", f"TTS lỗi ({e}) → dùng mock WAV giữ luồng không bị khựng.")
            try:
                res = await synthesize_speech(item.tts_text, settings, engine_override="mock", use_cache=False)
                item.audio_path = res["audio_path"]
                item.audio_url = res["url"]
                item.duration_sec = res["duration_sec"]
                item.tts_status = "ready"
            except Exception:
                item.tts_status = "failed"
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

                item = self.queue.pop(0)
                settings = self.db.get_settings()
                # Wait briefly if prefetch is currently synthesizing this item
                wait_t = 0.0
                while item.tts_status == "generating" and wait_t < 12.0 and self.state == "running":
                    await asyncio.sleep(0.08)
                    wait_t += 0.08
                if item.tts_status == "pending":
                    await self._synthesize_item(item, settings)

                if self.state != "running":
                    self.queue.insert(0, item)
                    continue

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

                self._stats["chunks_spoken"] += 1
                self.active_item = None
                await self.broadcast("chunk_end", {"id": item.id})
                if self._stats["chunks_spoken"] % 10 == 0:
                    self.db.save_stats(self._stats)

                gap = max(0.05, min(1.0, float(settings.get("sentence_gap_ms") or 200) / 1000.0))
                if not self._interrupt_event.is_set() and self.state == "running":
                    await asyncio.sleep(gap)
            except asyncio.CancelledError:
                break
            except Exception as e:
                await self.log("ERROR", "PLAYBACK", str(e))
                self.active_item = None
                await asyncio.sleep(0.4)

    async def _play_via_livetalking(self, item: QueueItem, settings: dict[str, Any], dur: float) -> None:
        base_url = settings.get("livetalking_url", "http://127.0.0.1:8010")
        drive_mode = settings.get("livetalking_drive_mode", "humanaudio")
        try:
            if drive_mode == "human_echo" or not item.audio_path or not item.audio_path.exists():
                await self.livetalking.send_text(base_url, item.tts_text, interrupt=False)
            else:
                await self.livetalking.send_audio(base_url, item.audio_path)
        except Exception as e:
            await self.log("WARN", "LIVETALKING", f"Gửi audio sang LiveTalking lỗi: {e}")
            await asyncio.sleep(dur)
            return

        # Small lead-in then poll /is_speaking
        await asyncio.sleep(min(0.4, dur * 0.25))
        t0 = time.time()
        saw_speaking = False
        while not self._interrupt_event.is_set() and (time.time() - t0) < dur + 4.0:
            speaking = await self.livetalking.is_speaking(base_url)
            if speaking:
                saw_speaking = True
            elif saw_speaking and (time.time() - t0) >= max(0.8, dur * 0.65):
                break
            elif not saw_speaking and (time.time() - t0) >= dur:
                break
            await asyncio.sleep(0.15)

    # --- Computed Stats & Snapshot ---
    def computed_stats(self) -> dict[str, Any]:
        s = dict(self._stats)
        total_c = int(s["comments_total"])
        saved_c = int(s["comments_t1_filtered"]) + int(s["comments_t2_faq"])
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
