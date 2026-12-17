from __future__ import annotations

import copy
import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .config import (
    DB_PATH,
    DEFAULT_SETTINGS,
    SEED_ANNOUNCEMENTS,
    SEED_BANNED_WORDS,
    SEED_FAQS,
    SEED_PERSONAS,
    SEED_PRODUCT,
    SEED_PRONUNCIATIONS,
)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class Database:
    def __init__(self, path: Path = DB_PATH) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._init_schema()
        self._seed_if_empty()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(str(self.path), check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    short_name TEXT DEFAULT '',
                    cart_index INTEGER DEFAULT 1,
                    original_price TEXT DEFAULT '',
                    sale_price TEXT DEFAULT '',
                    voucher_note TEXT DEFAULT '',
                    badge TEXT DEFAULT '',
                    usp TEXT DEFAULT '',
                    specs TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    shipping_policy TEXT DEFAULT '',
                    return_policy TEXT DEFAULT '',
                    target_audience TEXT DEFAULT '',
                    tone TEXT DEFAULT '',
                    is_pinned INTEGER DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS script_blocks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    category TEXT DEFAULT 'Giới thiệu',
                    title TEXT DEFAULT '',
                    content TEXT NOT NULL,
                    sort_order INTEGER DEFAULT 0,
                    enabled INTEGER DEFAULT 1,
                    angle TEXT DEFAULT 'tổng quan',
                    created_at REAL NOT NULL,
                    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS faqs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    keywords TEXT DEFAULT '',
                    samples TEXT DEFAULT '',
                    spoken_reply TEXT NOT NULL,
                    text_reply TEXT DEFAULT '',
                    priority INTEGER DEFAULT 1,
                    cache_audio INTEGER DEFAULT 1,
                    enabled INTEGER DEFAULT 1,
                    hit_count INTEGER DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pronunciation_rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pattern TEXT NOT NULL,
                    replacement TEXT NOT NULL,
                    is_regex INTEGER DEFAULT 0,
                    note TEXT DEFAULT '',
                    enabled INTEGER DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS banned_words (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pattern TEXT NOT NULL,
                    action TEXT DEFAULT 'replace',
                    replacement TEXT DEFAULT '',
                    reason TEXT DEFAULT '',
                    enabled INTEGER DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS stats (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    data TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    level TEXT NOT NULL,
                    category TEXT NOT NULL,
                    message TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS personas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    host_name TEXT NOT NULL,
                    style TEXT NOT NULL,
                    is_active INTEGER DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS announcements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    interval_min INTEGER DEFAULT 10,
                    priority INTEGER DEFAULT 2,
                    enabled INTEGER DEFAULT 1,
                    last_fired_at REAL DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS kb_docs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    filename TEXT DEFAULT '',
                    content TEXT NOT NULL,
                    chunk_count INTEGER DEFAULT 0,
                    enabled INTEGER DEFAULT 1,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS blocked_users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nickname TEXT NOT NULL,
                    norm_key TEXT NOT NULL UNIQUE,
                    reason TEXT DEFAULT '',
                    created_at REAL NOT NULL
                );
                """
            )
            # Safe idempotent migration: add audio_file to script_blocks if missing
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(script_blocks)").fetchall()}
            if "audio_file" not in cols:
                conn.execute("ALTER TABLE script_blocks ADD COLUMN audio_file TEXT DEFAULT ''")

    def _seed_if_empty(self) -> None:
        now = time.time()
        with self._conn() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()
            if row and row["c"] == 0:
                cols = list(SEED_PRODUCT.keys()) + ["created_at", "updated_at"]
                vals = list(SEED_PRODUCT.values()) + [now, now]
                placeholders = ",".join("?" * len(cols))
                cur = conn.execute(
                    f"INSERT INTO products ({','.join(cols)}) VALUES ({placeholders})", vals
                )
                pid = cur.lastrowid
                # Seed initial ready-to-run script blocks from the demo product
                from .services.llm_client import generate_offline_script_blocks

                demo_prod = dict(SEED_PRODUCT, id=pid)
                blocks = generate_offline_script_blocks(demo_prod, count=12, angle="tổng quan")
                for idx, b in enumerate(blocks):
                    conn.execute(
                        """
                        INSERT INTO script_blocks (product_id, category, title, content, sort_order, enabled, angle, created_at)
                        VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                        """,
                        (pid, b["category"], b["title"], b["content"], idx, "tổng quan", now),
                    )

            row = conn.execute("SELECT COUNT(*) AS c FROM faqs").fetchone()
            if row and row["c"] == 0:
                for f in SEED_FAQS:
                    conn.execute(
                        """
                        INSERT INTO faqs (title, keywords, samples, spoken_reply, text_reply, priority, cache_audio, enabled, hit_count, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0, ?)
                        """,
                        (
                            f["title"],
                            f["keywords"],
                            f["samples"],
                            f["spoken_reply"],
                            f["text_reply"],
                            f["priority"],
                            f["cache_audio"],
                            now,
                        ),
                    )

            row = conn.execute("SELECT COUNT(*) AS c FROM pronunciation_rules").fetchone()
            if row and row["c"] == 0:
                conn.executemany(
                    "INSERT INTO pronunciation_rules (pattern, replacement, is_regex, note, enabled) VALUES (?, ?, ?, ?, 1)",
                    SEED_PRONUNCIATIONS,
                )

            row = conn.execute("SELECT COUNT(*) AS c FROM banned_words").fetchone()
            if row and row["c"] == 0:
                conn.executemany(
                    "INSERT INTO banned_words (pattern, action, replacement, reason, enabled) VALUES (?, ?, ?, ?, 1)",
                    SEED_BANNED_WORDS,
                )

            row = conn.execute("SELECT data FROM stats WHERE id = 1").fetchone()
            if not row:
                conn.execute("INSERT INTO stats (id, data) VALUES (1, ?)", (json.dumps(self._empty_stats()),))

            row = conn.execute("SELECT COUNT(*) AS c FROM personas").fetchone()
            if row and row["c"] == 0:
                for p in SEED_PERSONAS:
                    conn.execute(
                        "INSERT INTO personas (name, host_name, style, is_active, created_at) VALUES (?, ?, ?, ?, ?)",
                        (p["name"], p["host_name"], p["style"], p["is_active"], now),
                    )

            row = conn.execute("SELECT COUNT(*) AS c FROM announcements").fetchone()
            if row and row["c"] == 0:
                for a in SEED_ANNOUNCEMENTS:
                    conn.execute(
                        "INSERT INTO announcements (title, content, interval_min, priority, enabled, last_fired_at, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
                        (a["title"], a["content"], a["interval_min"], a["priority"], a["enabled"], now),
                    )

    @staticmethod
    def _empty_stats() -> dict[str, Any]:
        return {
            "comments_total": 0,
            "comments_t1_filtered": 0,
            "comments_guard": 0,
            "comments_off_topic": 0,
            "comments_complaint": 0,
            "comments_t2_faq": 0,
            "comments_t3_llm": 0,
            "joins_greeted": 0,
            "gifts_thanked": 0,
            "chunks_spoken": 0,
            "script_cycles": 0,
            "llm_calls": 0,
            "prompt_tokens": 0,
            "cached_tokens": 0,
            "completion_tokens": 0,
            "cost_usd": 0.0,
            "tts_calls": 0,
            "tts_cache_hits": 0,
            "avg_tts_ms": 0.0,
            "avg_llm_ms": 0.0,
            "avg_reply_latency_sec": 0.0,
            "last_reset_at": time.time(),
        }

    # --- Settings ---
    def get_settings(self) -> dict[str, Any]:
        with self._conn() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        saved: dict[str, Any] = {}
        for r in rows:
            try:
                saved[r["key"]] = json.loads(r["value"])
            except json.JSONDecodeError:
                saved[r["key"]] = r["value"]
        return _deep_merge(DEFAULT_SETTINGS, saved)

    def update_settings(self, values: dict[str, Any]) -> dict[str, Any]:
        current = self.get_settings()
        merged = _deep_merge(current, values)
        with self._conn() as conn:
            for k, v in merged.items():
                conn.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (k, json.dumps(v, ensure_ascii=False)),
                )
        return merged

    # --- Products ---
    def list_products(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM products ORDER BY is_pinned DESC, cart_index ASC, id ASC").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                cnt = conn.execute("SELECT COUNT(*) AS c FROM script_blocks WHERE product_id = ?", (d["id"],)).fetchone()
                d["script_count"] = cnt["c"] if cnt else 0
                out.append(d)
            return out

    def get_product(self, pid: int) -> dict[str, Any] | None:
        with self._conn() as conn:
            r = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
            return dict(r) if r else None

    def get_pinned_product(self) -> dict[str, Any] | None:
        with self._conn() as conn:
            r = conn.execute("SELECT * FROM products ORDER BY is_pinned DESC, id ASC LIMIT 1").fetchone()
            return dict(r) if r else None

    def create_product(self, data: dict[str, Any]) -> dict[str, Any]:
        now = time.time()
        with self._conn() as conn:
            if data.get("is_pinned"):
                conn.execute("UPDATE products SET is_pinned = 0")
            cols = list(data.keys()) + ["created_at", "updated_at"]
            vals = list(data.values()) + [now, now]
            cur = conn.execute(
                f"INSERT INTO products ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals
            )
            return dict(conn.execute("SELECT * FROM products WHERE id = ?", (cur.lastrowid,)).fetchone())

    def update_product(self, pid: int, data: dict[str, Any]) -> dict[str, Any] | None:
        with self._conn() as conn:
            if not conn.execute("SELECT 1 FROM products WHERE id = ?", (pid,)).fetchone():
                return None
            if data.get("is_pinned"):
                conn.execute("UPDATE products SET is_pinned = 0")
            data = dict(data, updated_at=time.time())
            sets = ",".join(f"{k}=?" for k in data.keys())
            conn.execute(f"UPDATE products SET {sets} WHERE id=?", list(data.values()) + [pid])
            return dict(conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone())

    def pin_product(self, pid: int) -> dict[str, Any] | None:
        with self._conn() as conn:
            if not conn.execute("SELECT 1 FROM products WHERE id = ?", (pid,)).fetchone():
                return None
            conn.execute("UPDATE products SET is_pinned = 0")
            conn.execute("UPDATE products SET is_pinned = 1, updated_at = ? WHERE id = ?", (time.time(), pid))
            return dict(conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone())

    def delete_product(self, pid: int) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM products WHERE id = ?", (pid,))
            return cur.rowcount > 0

    # --- Script Blocks ---
    def list_scripts(self, product_id: int | None = None, enabled_only: bool = False) -> list[dict[str, Any]]:
        q = "SELECT * FROM script_blocks WHERE 1=1"
        params: list[Any] = []
        if product_id is not None:
            q += " AND product_id = ?"
            params.append(product_id)
        if enabled_only:
            q += " AND enabled = 1"
        q += " ORDER BY sort_order ASC, id ASC"
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(q, params).fetchall()]

    def create_script(self, data: dict[str, Any]) -> dict[str, Any]:
        now = time.time()
        with self._conn() as conn:
            if data.get("sort_order", 0) == 0:
                r = conn.execute(
                    "SELECT COALESCE(MAX(sort_order), -1) + 1 AS nxt FROM script_blocks WHERE product_id = ?",
                    (data["product_id"],),
                ).fetchone()
                data["sort_order"] = r["nxt"] if r else 0
            cols = list(data.keys()) + ["created_at"]
            vals = list(data.values()) + [now]
            cur = conn.execute(
                f"INSERT INTO script_blocks ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals
            )
            return dict(conn.execute("SELECT * FROM script_blocks WHERE id = ?", (cur.lastrowid,)).fetchone())

    def replace_or_append_scripts(
        self, product_id: int, blocks: list[dict[str, Any]], angle: str, replace: bool
    ) -> list[dict[str, Any]]:
        now = time.time()
        with self._conn() as conn:
            if replace:
                conn.execute("DELETE FROM script_blocks WHERE product_id = ?", (product_id,))
                start_order = 0
            else:
                r = conn.execute(
                    "SELECT COALESCE(MAX(sort_order), -1) + 1 AS nxt FROM script_blocks WHERE product_id = ?",
                    (product_id,),
                ).fetchone()
                start_order = r["nxt"] if r else 0
            for idx, b in enumerate(blocks):
                conn.execute(
                    """
                    INSERT INTO script_blocks (product_id, category, title, content, sort_order, enabled, angle, created_at)
                    VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (
                        product_id,
                        b.get("category", "Giới thiệu"),
                        b.get("title", f"Đoạn {start_order + idx + 1}"),
                        b["content"],
                        start_order + idx,
                        angle,
                        now,
                    ),
                )
        return self.list_scripts(product_id)

    def update_script(self, sid: int, data: dict[str, Any]) -> dict[str, Any] | None:
        with self._conn() as conn:
            if not conn.execute("SELECT 1 FROM script_blocks WHERE id = ?", (sid,)).fetchone():
                return None
            sets = ",".join(f"{k}=?" for k in data.keys())
            conn.execute(f"UPDATE script_blocks SET {sets} WHERE id=?", list(data.values()) + [sid])
            return dict(conn.execute("SELECT * FROM script_blocks WHERE id = ?", (sid,)).fetchone())

    def delete_script(self, sid: int) -> bool:
        with self._conn() as conn:
            return conn.execute("DELETE FROM script_blocks WHERE id = ?", (sid,)).rowcount > 0

    def reorder_scripts(self, ordered_ids: list[int]) -> None:
        with self._conn() as conn:
            for idx, sid in enumerate(ordered_ids):
                conn.execute("UPDATE script_blocks SET sort_order = ? WHERE id = ?", (idx, sid))

    # --- FAQs ---
    def list_faqs(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        q = "SELECT * FROM faqs" + (" WHERE enabled = 1" if enabled_only else "") + " ORDER BY priority ASC, hit_count DESC, id ASC"
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(q).fetchall()]

    def create_faq(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._conn() as conn:
            cols = list(data.keys()) + ["created_at"]
            vals = list(data.values()) + [time.time()]
            cur = conn.execute(f"INSERT INTO faqs ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
            return dict(conn.execute("SELECT * FROM faqs WHERE id = ?", (cur.lastrowid,)).fetchone())

    def update_faq(self, fid: int, data: dict[str, Any]) -> dict[str, Any] | None:
        with self._conn() as conn:
            if not conn.execute("SELECT 1 FROM faqs WHERE id = ?", (fid,)).fetchone():
                return None
            sets = ",".join(f"{k}=?" for k in data.keys())
            conn.execute(f"UPDATE faqs SET {sets} WHERE id=?", list(data.values()) + [fid])
            return dict(conn.execute("SELECT * FROM faqs WHERE id = ?", (fid,)).fetchone())

    def increment_faq_hit(self, fid: int) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE faqs SET hit_count = hit_count + 1 WHERE id = ?", (fid,))

    def delete_faq(self, fid: int) -> bool:
        with self._conn() as conn:
            return conn.execute("DELETE FROM faqs WHERE id = ?", (fid,)).rowcount > 0

    # --- Pronunciations ---
    def list_pronunciations(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        q = "SELECT * FROM pronunciation_rules" + (" WHERE enabled = 1" if enabled_only else "") + " ORDER BY LENGTH(pattern) DESC, id ASC"
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(q).fetchall()]

    def create_pronunciation(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._conn() as conn:
            cols = list(data.keys())
            cur = conn.execute(
                f"INSERT INTO pronunciation_rules ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                list(data.values()),
            )
            return dict(conn.execute("SELECT * FROM pronunciation_rules WHERE id = ?", (cur.lastrowid,)).fetchone())

    def update_pronunciation(self, rid: int, data: dict[str, Any]) -> dict[str, Any] | None:
        with self._conn() as conn:
            if not conn.execute("SELECT 1 FROM pronunciation_rules WHERE id = ?", (rid,)).fetchone():
                return None
            sets = ",".join(f"{k}=?" for k in data.keys())
            conn.execute(f"UPDATE pronunciation_rules SET {sets} WHERE id=?", list(data.values()) + [rid])
            return dict(conn.execute("SELECT * FROM pronunciation_rules WHERE id = ?", (rid,)).fetchone())

    def delete_pronunciation(self, rid: int) -> bool:
        with self._conn() as conn:
            return conn.execute("DELETE FROM pronunciation_rules WHERE id = ?", (rid,)).rowcount > 0

    # --- Banned words ---
    def list_banned_words(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        q = "SELECT * FROM banned_words" + (" WHERE enabled = 1" if enabled_only else "") + " ORDER BY LENGTH(pattern) DESC, id ASC"
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(q).fetchall()]

    def create_banned_word(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._conn() as conn:
            cols = list(data.keys())
            cur = conn.execute(
                f"INSERT INTO banned_words ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                list(data.values()),
            )
            return dict(conn.execute("SELECT * FROM banned_words WHERE id = ?", (cur.lastrowid,)).fetchone())

    def update_banned_word(self, bid: int, data: dict[str, Any]) -> dict[str, Any] | None:
        with self._conn() as conn:
            if not conn.execute("SELECT 1 FROM banned_words WHERE id = ?", (bid,)).fetchone():
                return None
            sets = ",".join(f"{k}=?" for k in data.keys())
            conn.execute(f"UPDATE banned_words SET {sets} WHERE id=?", list(data.values()) + [bid])
            return dict(conn.execute("SELECT * FROM banned_words WHERE id = ?", (bid,)).fetchone())

    def delete_banned_word(self, bid: int) -> bool:
        with self._conn() as conn:
            return conn.execute("DELETE FROM banned_words WHERE id = ?", (bid,)).rowcount > 0

    # --- Stats ---
    def get_stats(self) -> dict[str, Any]:
        with self._conn() as conn:
            r = conn.execute("SELECT data FROM stats WHERE id = 1").fetchone()
        base = self._empty_stats()
        if r:
            try:
                base.update(json.loads(r["data"]))
            except json.JSONDecodeError:
                pass
        return base

    def save_stats(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._conn() as conn:
            conn.execute("UPDATE stats SET data = ? WHERE id = 1", (json.dumps(data),))
        return data

    def reset_stats(self) -> dict[str, Any]:
        return self.save_stats(self._empty_stats())

    # --- Activity logs ---
    def add_log(self, level: str, category: str, message: str) -> dict[str, Any]:
        ts = time.time()
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO activity_logs (ts, level, category, message) VALUES (?, ?, ?, ?)",
                (ts, level, category, message),
            )
            conn.execute(
                "DELETE FROM activity_logs WHERE id NOT IN (SELECT id FROM activity_logs ORDER BY id DESC LIMIT 500)"
            )
            return {"id": cur.lastrowid, "ts": ts, "level": level, "category": category, "message": message}

    def list_logs(self, limit: int = 120) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in reversed(rows)]

    def clear_logs(self) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM activity_logs")

    # --- Personas ---
    def list_personas(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM personas ORDER BY is_active DESC, id ASC").fetchall()]

    def create_persona(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._conn() as conn:
            if data.get("is_active"):
                conn.execute("UPDATE personas SET is_active = 0")
            cur = conn.execute(
                "INSERT INTO personas (name, host_name, style, is_active, created_at) VALUES (?, ?, ?, ?, ?)",
                (data["name"], data["host_name"], data["style"], int(data.get("is_active") or 0), time.time()),
            )
            p = dict(conn.execute("SELECT * FROM personas WHERE id = ?", (cur.lastrowid,)).fetchone())
        if p["is_active"]:
            self.update_settings({"host_name": p["host_name"], "host_persona": p["style"]})
        return p

    def update_persona(self, pid: int, data: dict[str, Any]) -> dict[str, Any] | None:
        with self._conn() as conn:
            if not conn.execute("SELECT 1 FROM personas WHERE id = ?", (pid,)).fetchone():
                return None
            if data.get("is_active"):
                conn.execute("UPDATE personas SET is_active = 0")
            conn.execute(
                "UPDATE personas SET name=?, host_name=?, style=?, is_active=? WHERE id=?",
                (data["name"], data["host_name"], data["style"], int(data.get("is_active") or 0), pid),
            )
            p = dict(conn.execute("SELECT * FROM personas WHERE id = ?", (pid,)).fetchone())
        if p["is_active"]:
            self.update_settings({"host_name": p["host_name"], "host_persona": p["style"]})
        return p

    def activate_persona(self, pid: int) -> dict[str, Any] | None:
        with self._conn() as conn:
            if not conn.execute("SELECT 1 FROM personas WHERE id = ?", (pid,)).fetchone():
                return None
            conn.execute("UPDATE personas SET is_active = 0")
            conn.execute("UPDATE personas SET is_active = 1 WHERE id = ?", (pid,))
            p = dict(conn.execute("SELECT * FROM personas WHERE id = ?", (pid,)).fetchone())
        self.update_settings({"host_name": p["host_name"], "host_persona": p["style"]})
        return p

    def delete_persona(self, pid: int) -> bool:
        with self._conn() as conn:
            return conn.execute("DELETE FROM personas WHERE id = ?", (pid,)).rowcount > 0

    # --- Announcements ---
    def list_announcements(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        q = "SELECT * FROM announcements" + (" WHERE enabled = 1" if enabled_only else "") + " ORDER BY id ASC"
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(q).fetchall()]

    def create_announcement(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO announcements (title, content, interval_min, priority, enabled, last_fired_at, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
                (data["title"], data["content"], int(data.get("interval_min") or 10), int(data.get("priority") or 2), int(data.get("enabled", 1)), time.time()),
            )
            return dict(conn.execute("SELECT * FROM announcements WHERE id = ?", (cur.lastrowid,)).fetchone())

    def update_announcement(self, aid: int, data: dict[str, Any]) -> dict[str, Any] | None:
        with self._conn() as conn:
            if not conn.execute("SELECT 1 FROM announcements WHERE id = ?", (aid,)).fetchone():
                return None
            conn.execute(
                "UPDATE announcements SET title=?, content=?, interval_min=?, priority=?, enabled=? WHERE id=?",
                (data["title"], data["content"], int(data.get("interval_min") or 10), int(data.get("priority") or 2), int(data.get("enabled", 1)), aid),
            )
            return dict(conn.execute("SELECT * FROM announcements WHERE id = ?", (aid,)).fetchone())

    def mark_announcement_fired(self, aid: int, ts: float | None = None) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE announcements SET last_fired_at = ? WHERE id = ?", (ts or time.time(), aid))

    def delete_announcement(self, aid: int) -> bool:
        with self._conn() as conn:
            return conn.execute("DELETE FROM announcements WHERE id = ?", (aid,)).rowcount > 0

    # --- Knowledge Base (RAG docs) ---
    def list_kb_docs(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        q = "SELECT * FROM kb_docs" + (" WHERE enabled = 1" if enabled_only else "") + " ORDER BY id DESC"
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(q).fetchall()]

    def create_kb_doc(self, title: str, content: str, filename: str = "", enabled: int = 1) -> dict[str, Any]:
        from .services.scope_guard import chunk_kb_text

        n_chunks = len(chunk_kb_text(content))
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO kb_docs (title, filename, content, chunk_count, enabled, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (title, filename, content, n_chunks, int(enabled), time.time()),
            )
            return dict(conn.execute("SELECT * FROM kb_docs WHERE id = ?", (cur.lastrowid,)).fetchone())

    def update_kb_doc(self, did: int, title: str, content: str, enabled: int = 1) -> dict[str, Any] | None:
        from .services.scope_guard import chunk_kb_text

        n_chunks = len(chunk_kb_text(content))
        with self._conn() as conn:
            if not conn.execute("SELECT 1 FROM kb_docs WHERE id = ?", (did,)).fetchone():
                return None
            conn.execute(
                "UPDATE kb_docs SET title=?, content=?, chunk_count=?, enabled=? WHERE id=?",
                (title, content, n_chunks, int(enabled), did),
            )
            return dict(conn.execute("SELECT * FROM kb_docs WHERE id = ?", (did,)).fetchone())

    def delete_kb_doc(self, did: int) -> bool:
        with self._conn() as conn:
            return conn.execute("DELETE FROM kb_docs WHERE id = ?", (did,)).rowcount > 0

    # --- Blocked Users ---
    def list_blocked_users(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM blocked_users ORDER BY id DESC").fetchall()]

    def is_user_blocked(self, nickname: str) -> bool:
        from .services.text_pipeline import sanitize_nickname, strip_diacritics

        key = strip_diacritics(sanitize_nickname(nickname)).lower().strip()
        raw_key = strip_diacritics((nickname or "")).lower().strip()
        with self._conn() as conn:
            r = conn.execute(
                "SELECT 1 FROM blocked_users WHERE norm_key = ? OR norm_key = ? LIMIT 1", (key, raw_key)
            ).fetchone()
            return r is not None

    def block_user(self, nickname: str, reason: str = "") -> dict[str, Any]:
        from .services.text_pipeline import sanitize_nickname, strip_diacritics

        clean = sanitize_nickname(nickname)
        key = strip_diacritics(clean if clean != "anh chị" else nickname).lower().strip()
        if not key:
            raise ValueError("Tên người dùng không hợp lệ.")
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO blocked_users (nickname, norm_key, reason, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(norm_key) DO UPDATE SET reason=excluded.reason
                """,
                (clean if clean != "anh chị" else nickname.strip(), key, reason, time.time()),
            )
            return dict(conn.execute("SELECT * FROM blocked_users WHERE norm_key = ?", (key,)).fetchone())

    def unblock_user(self, uid: int) -> bool:
        with self._conn() as conn:
            return conn.execute("DELETE FROM blocked_users WHERE id = ?", (uid,)).rowcount > 0

    # --- Export / Import ---
    def export_snapshot(self, include_secrets: bool = False) -> dict[str, Any]:
        settings = self.get_settings()
        if not include_secrets:
            for secret_k in ("llm_api_key", "tts_api_key", "obs_password", "eulerstream_api_key", "livetalking_api_key"):
                settings[secret_k] = ""
        return {
            "version": 2,
            "exported_at": time.time(),
            "settings": settings,
            "products": self.list_products(),
            "scripts": self.list_scripts(),
            "faqs": self.list_faqs(),
            "pronunciations": self.list_pronunciations(),
            "banned_words": self.list_banned_words(),
            "personas": self.list_personas(),
            "announcements": self.list_announcements(),
            "kb_docs": self.list_kb_docs(),
            "blocked_users": self.list_blocked_users(),
        }

    def import_snapshot(self, snap: dict[str, Any]) -> None:
        now = time.time()
        if isinstance(snap.get("settings"), dict):
            # Keep existing local secrets if incoming secret is empty
            cur_s = self.get_settings()
            incoming = copy.deepcopy(snap["settings"])
            for secret_k in ("llm_api_key", "tts_api_key", "obs_password", "eulerstream_api_key", "livetalking_api_key"):
                if not incoming.get(secret_k) and cur_s.get(secret_k):
                    incoming[secret_k] = cur_s[secret_k]
            self.update_settings(incoming)

        with self._conn() as conn:
            id_map: dict[int, int] = {}
            if isinstance(snap.get("products"), list):
                conn.execute("DELETE FROM script_blocks")
                conn.execute("DELETE FROM products")
                for p in snap["products"]:
                    old_id = p.get("id")
                    fields = {k: p.get(k, "") for k in SEED_PRODUCT.keys()}
                    fields["cart_index"] = int(p.get("cart_index") or 1)
                    fields["is_pinned"] = int(p.get("is_pinned") or 0)
                    cols = list(fields.keys()) + ["created_at", "updated_at"]
                    cur = conn.execute(
                        f"INSERT INTO products ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                        list(fields.values()) + [now, now],
                    )
                    if old_id is not None:
                        id_map[int(old_id)] = int(cur.lastrowid)

            if isinstance(snap.get("scripts"), list) and id_map:
                for b in snap["scripts"]:
                    new_pid = id_map.get(int(b.get("product_id", -1)))
                    if new_pid is None:
                        continue
                    conn.execute(
                        """
                        INSERT INTO script_blocks (product_id, category, title, content, audio_file, sort_order, enabled, angle, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            new_pid,
                            b.get("category", "Giới thiệu"),
                            b.get("title", ""),
                            b.get("content", ""),
                            b.get("audio_file", ""),
                            int(b.get("sort_order", 0)),
                            int(b.get("enabled", 1)),
                            b.get("angle", "tổng quan"),
                            now,
                        ),
                    )

            if isinstance(snap.get("faqs"), list):
                conn.execute("DELETE FROM faqs")
                for f in snap["faqs"]:
                    conn.execute(
                        """
                        INSERT INTO faqs (title, keywords, samples, spoken_reply, text_reply, priority, cache_audio, enabled, hit_count, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                        """,
                        (
                            f.get("title", ""),
                            f.get("keywords", ""),
                            f.get("samples", ""),
                            f.get("spoken_reply", ""),
                            f.get("text_reply", ""),
                            int(f.get("priority", 1)),
                            int(f.get("cache_audio", 1)),
                            int(f.get("enabled", 1)),
                            now,
                        ),
                    )

            if isinstance(snap.get("pronunciations"), list):
                conn.execute("DELETE FROM pronunciation_rules")
                for r in snap["pronunciations"]:
                    conn.execute(
                        "INSERT INTO pronunciation_rules (pattern, replacement, is_regex, note, enabled) VALUES (?, ?, ?, ?, ?)",
                        (
                            r.get("pattern", ""),
                            r.get("replacement", ""),
                            int(r.get("is_regex", 0)),
                            r.get("note", ""),
                            int(r.get("enabled", 1)),
                        ),
                    )

            if isinstance(snap.get("banned_words"), list):
                conn.execute("DELETE FROM banned_words")
                for r in snap["banned_words"]:
                    conn.execute(
                        "INSERT INTO banned_words (pattern, action, replacement, reason, enabled) VALUES (?, ?, ?, ?, ?)",
                        (
                            r.get("pattern", ""),
                            r.get("action", "replace"),
                            r.get("replacement", ""),
                            r.get("reason", ""),
                            int(r.get("enabled", 1)),
                        ),
                    )

            if isinstance(snap.get("personas"), list):
                conn.execute("DELETE FROM personas")
                for p in snap["personas"]:
                    conn.execute(
                        "INSERT INTO personas (name, host_name, style, is_active, created_at) VALUES (?, ?, ?, ?, ?)",
                        (p.get("name", ""), p.get("host_name", ""), p.get("style", ""), int(p.get("is_active", 0)), now),
                    )

            if isinstance(snap.get("announcements"), list):
                conn.execute("DELETE FROM announcements")
                for a in snap["announcements"]:
                    conn.execute(
                        "INSERT INTO announcements (title, content, interval_min, priority, enabled, last_fired_at, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
                        (a.get("title", ""), a.get("content", ""), int(a.get("interval_min", 10)), int(a.get("priority", 2)), int(a.get("enabled", 1)), now),
                    )

            if isinstance(snap.get("kb_docs"), list):
                conn.execute("DELETE FROM kb_docs")
                for d in snap["kb_docs"]:
                    conn.execute(
                        "INSERT INTO kb_docs (title, filename, content, chunk_count, enabled, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (d.get("title", ""), d.get("filename", ""), d.get("content", ""), int(d.get("chunk_count", 0)), int(d.get("enabled", 1)), now),
                    )

            if isinstance(snap.get("blocked_users"), list):
                conn.execute("DELETE FROM blocked_users")
                for u in snap["blocked_users"]:
                    if u.get("norm_key"):
                        conn.execute(
                            "INSERT OR IGNORE INTO blocked_users (nickname, norm_key, reason, created_at) VALUES (?, ?, ?, ?)",
                            (u.get("nickname", ""), u["norm_key"], u.get("reason", ""), now),
                        )
