from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import SEED_BANNED_WORDS, SEED_FAQS, SEED_PRONUNCIATIONS
from app.database import Database
from app.main import app
from app.services.text_pipeline import (
    apply_banned_words,
    detect_priority,
    is_noise_comment,
    match_faq,
    normalize_for_tts,
    sanitize_nickname,
    split_into_sentence_chunks,
)


def test_sanitize_nickname_fixes_reference_bugs():
    assert sanitize_nickname("Mia Store Store 💗") == "Mia Store"
    assert sanitize_nickname("user849201948") == "anh chị"
    assert sanitize_nickname("✨🌸") == "anh chị"
    assert sanitize_nickname("Minh Anh_99") == "Minh Anh 99"
    assert sanitize_nickname("Shop Shop Hà Nội") == "Shop Hà Nội"


def test_noise_filter():
    for s in ["", "   ", ".", "...", "chấm", "💗🔥", "aaaaaa", "11111", "ok", "@banbe"]:
        noisy, _ = is_noise_comment(s)
        assert noisy, f"Expected noise for {s!r}"
    for s in ["Giá sao e", "Ship hà nội bao lâu", "Cho chị 2 thùng", "1m60 52kg mặc size gì"]:
        noisy, _ = is_noise_comment(s)
        assert not noisy, f"Expected valid comment for {s!r}"


def test_priority_detection():
    assert detect_priority("Cho chị chốt 2 thùng nhé") == 0
    assert detect_priority("Lỗi đặt không bấm được giỏ hàng") == 0
    assert detect_priority("Giá sao e") == 1


def test_pronunciation_and_numbers():
    rules = [{"pattern": p, "replacement": r, "is_regex": ir, "enabled": 1} for p, r, ir, _ in SEED_PRONUNCIATIONS]
    out = normalize_for_tts("TOPGIA 119k fs HN, cao 1m60 nặng 52kg, 100% bột gỗ, giao 1-2 ngày", rules)
    assert "Tốp Gia" in out
    assert "một trăm mười chín nghìn" in out
    assert "phờ ri síp" in out
    assert "Hà Nội" in out
    assert "một mét sáu mươi" in out
    assert "năm mươi hai cân" in out
    assert "một trăm phần trăm" in out
    assert "một đến hai ngày" in out


def test_banned_words_guard():
    rules = [{"pattern": p, "action": a, "replacement": r, "reason": rs, "enabled": 1} for p, a, r, rs in SEED_BANNED_WORDS]
    cleaned, matches, blocked = apply_banned_words("Nhắn zalo hoặc sang shopee mua nhé", rules)
    assert not blocked
    assert len(matches) == 2
    assert "zalo" not in cleaned.lower()
    assert "shopee" not in cleaned.lower()

    _, _, blocked2 = apply_banned_words("Anh chuyển khoản riêng cho em", rules)
    assert blocked2


def test_faq_matching():
    faqs = [dict(f, id=i + 1, enabled=1) for i, f in enumerate(SEED_FAQS)]
    m1, s1 = match_faq("Giá sao e", faqs)
    assert m1 is not None and "giá" in m1["title"].lower() and s1 >= 0.7
    m2, s2 = match_faq("Ship hà nội bao lâu e", faqs)
    assert m2 is not None and "giao hàng" in m2["title"].lower() and s2 >= 0.7
    m3, _ = match_faq("Giấy này lau kính ô tô có bị xước không shop", faqs, threshold=0.72)
    assert m3 is None


def test_sentence_chunk_splitting():
    long_text = (
        "Xin chào cả nhà mới vào phiên live của em hôm nay nha. "
        "Đây là thùng sáu bịch khăn giấy rút đáy bốn lớp siêu mềm mịn, dai tự nhiên, thấm hút tốt, "
        "gặp nước không mủn bụi giấy, lại còn tặng kèm hai móc treo tường cực kỳ tiện lợi cho cả gia đình. "
        "Bấm giỏ hàng ngay!"
    )
    chunks = split_into_sentence_chunks(long_text, min_words=6, max_words=20)
    assert len(chunks) >= 3
    for c in chunks:
        assert len(c.split()) <= 24


def test_api_bootstrap_and_dry_run():
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200 and r.json()["ok"] is True

        b = client.get("/api/bootstrap")
        assert b.status_code == 200
        data = b.json()
        assert len(data["products"]) >= 1
        assert len(data["faqs"]) >= 5

        dr = client.post("/api/test/pipeline", json={"nickname": "Mia Store Store 💗", "comment": "Giá sao e"})
        assert dr.status_code == 200
        res = dr.json()
        assert res["clean_nickname"] == "Mia Store"
        assert res["tier"] == "T2_FAQ_CACHE"
        assert res["tokens_saved"] is True
        assert "Giá sao e hỏi" not in res["preview_spoken"]

        tg = client.post("/api/test/text-guard", json={"text": "TOPGIA giảm 99k, nhắn zalo nhận fs!"})
        assert tg.status_code == 200
        assert "Tốp Gia" in tg.json()["after_tts_normalize"]
