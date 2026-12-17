from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from typing import Any

_VI_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def strip_diacritics(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def read_vi_int(n: int) -> str:
    if n < 0:
        return "âm " + read_vi_int(-n)
    if n < 10:
        return _VI_DIGITS[n]
    if n < 20:
        unit = n % 10
        if unit == 0:
            return "mười"
        if unit == 5:
            return "mười lăm"
        return f"mười {_VI_DIGITS[unit]}"
    if n < 100:
        tens, unit = divmod(n, 10)
        base = f"{_VI_DIGITS[tens]} mươi"
        if unit == 0:
            return base
        if unit == 1:
            return f"{base} mốt"
        if unit == 5:
            return f"{base} lăm"
        if unit == 4:
            return f"{base} tư"
        return f"{base} {_VI_DIGITS[unit]}"
    if n < 1000:
        hundreds, rem = divmod(n, 100)
        base = f"{_VI_DIGITS[hundreds]} trăm"
        if rem == 0:
            return base
        if rem < 10:
            return f"{base} lẻ {_VI_DIGITS[rem]}"
        return f"{base} {read_vi_int(rem)}"
    if n < 1_000_000:
        thousands, rem = divmod(n, 1000)
        base = f"{read_vi_int(thousands)} nghìn"
        if rem == 0:
            return base
        if rem < 100:
            return f"{base} không trăm " + (f"lẻ {_VI_DIGITS[rem]}" if rem < 10 else read_vi_int(rem))
        return f"{base} {read_vi_int(rem)}"
    if n < 1_000_000_000:
        millions, rem = divmod(n, 1_000_000)
        base = f"{read_vi_int(millions)} triệu"
        if rem == 0:
            return base
        return f"{base} {read_vi_int(rem)}"
    return str(n)


def sanitize_nickname(raw: str) -> str:
    """Clean viewer nickname for natural speech and eliminate duplicates like 'Mia Store Store'."""
    if not raw:
        return "anh chị"
    # Keep letters (including Vietnamese), digits, spaces, apostrophe
    cleaned = re.sub(r"[^\w\s]", " ", raw, flags=re.UNICODE)
    cleaned = cleaned.replace("_", " ")
    # Collapse repeated whitespace
    tokens = [t for t in cleaned.split() if t]
    if not tokens:
        return "anh chị"
    # Drop pure generic user123456 handles
    joined = "".join(tokens).lower()
    if re.fullmatch(r"(user)?\d{5,}", joined):
        return "anh chị"
    # Remove consecutive duplicate words (case-insensitive) -> fixes "Mia Store Store"
    deduped: list[str] = []
    for t in tokens:
        if deduped and strip_diacritics(deduped[-1]).lower() == strip_diacritics(t).lower():
            continue
        deduped.append(t)
    # Limit spoken length to at most 3 words so TTS flows cleanly
    result = " ".join(deduped[:3]).strip()
    if len(result) < 2 or re.fullmatch(r"\d+", result):
        return "anh chị"
    return result


def format_call_name(nickname: str) -> str:
    clean = sanitize_nickname(nickname)
    if clean in ("anh chị", "bạn"):
        return clean
    return f"bạn {clean}"


_NOISE_EXACT = {
    "cham", "h", "hi", "helo", "hello", "ok", "oke", "okela", "okie", "up",
    "like", "tim", "haha", "hihi", "hehe", "kk", "kkk", "kkkk", "lol",
    "a", "e", "o", "u", "i", "k", "ko", "uk", "uh", "u", "yes", "no", ".", "..", "...",
}


def is_noise_comment(text: str) -> tuple[bool, str]:
    if not text or not text.strip():
        return True, "rỗng"
    stripped = text.strip()
    if stripped.startswith("@") and len(stripped.split()) <= 2:
        return True, "chỉ tag tên"
    alpha_num = re.findall(r"[0-9A-Za-zÀ-ỹ]", stripped)
    if len(alpha_num) <= 1:
        return True, "chỉ icon/ký tự"
    norm = strip_diacritics("".join(re.findall(r"[0-9A-Za-zÀ-ỹ\s]", stripped))).lower().strip()
    norm = re.sub(r"\s+", " ", norm)
    if norm in _NOISE_EXACT:
        return True, "từ rác/ngắn"
    # Single repeated character like "aaaaaa" or "111111"
    compact = norm.replace(" ", "")
    if len(set(compact)) <= 1:
        return True, "ký tự lặp"
    if re.fullmatch(r"\d+", compact) and len(compact) > 2:
        return True, "chỉ chứa số"
    return False, ""


_P0_PATTERNS = [
    r"\bchot\b", r"\bmua\b", r"\bdat\b", r"\blen don\b", r"\blay\b",
    r"\bcho (em|chi|anh|minh) \d", r"\bloi dat\b", r"\bkhong bam duoc\b",
    r"\bk bam duoc\b", r"\bdat o dau\b", r"\bchot don\b", r"\bthanh toan\b",
]


def detect_priority(text: str) -> int:
    """0 = urgent/closing intent (P0), 1 = normal product question (P1)."""
    norm = strip_diacritics(text).lower()
    for pat in _P0_PATTERNS:
        if re.search(pat, norm):
            return 0
    return 1


def apply_banned_words(text: str, rules: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]], bool]:
    """Filter banned terms. Returns (cleaned_text, matches, blocked)."""
    cleaned = text
    matches: list[dict[str, Any]] = []
    blocked = False
    for r in rules:
        if not r.get("enabled", 1):
            continue
        pat = (r.get("pattern") or "").strip()
        if not pat:
            continue
        action = r.get("action", "replace")
        repl = r.get("replacement") or ""
        regex = re.compile(re.escape(pat), flags=re.IGNORECASE)
        if regex.search(cleaned):
            matches.append({"pattern": pat, "action": action, "reason": r.get("reason", "")})
            if action == "block":
                blocked = True
            else:
                cleaned = regex.sub(repl, cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned, matches, blocked


def _expand_vietnamese_numbers(text: str) -> str:
    # 1.5tr / 2tr
    def _tr(m: re.Match[str]) -> str:
        val = float(m.group(1).replace(",", "."))
        return read_vi_int(int(round(val * 1_000_000))) + " đồng"

    text = re.sub(r"\b(\d+(?:[.,]\d+)?)\s*(?:tr|triệu)\b", _tr, text, flags=re.IGNORECASE)

    # 119.000đ or 119000đ
    def _vnd(m: re.Match[str]) -> str:
        digits = int(m.group(1).replace(".", "").replace(",", ""))
        return read_vi_int(digits) + " đồng"

    text = re.sub(r"\b(\d{1,3}(?:[.,]\d{3})+|\d{4,7})\s*(?:đ|vnđ|vnd)\b", _vnd, text, flags=re.IGNORECASE)

    # 99k–119k or 199k
    def _k_range(m: re.Match[str]) -> str:
        a, b = int(m.group(1)), int(m.group(2))
        return f"{read_vi_int(a)} đến {read_vi_int(b)} nghìn"

    text = re.sub(r"\b(\d{1,4})\s*k?\s*[–\-~]\s*(\d{1,4})\s*k\b", _k_range, text, flags=re.IGNORECASE)

    def _k(m: re.Match[str]) -> str:
        return f"{read_vi_int(int(m.group(1)))} nghìn"

    text = re.sub(r"\b(\d{1,4})\s*k\b", _k, text, flags=re.IGNORECASE)

    # 1m60 -> một mét sáu mươi
    def _height(m: re.Match[str]) -> str:
        meters = int(m.group(1))
        cm = m.group(2)
        if cm:
            cm_val = int(cm) * 10 if len(cm) == 1 else int(cm)
            return f"{read_vi_int(meters)} mét {read_vi_int(cm_val)}"
        return f"{read_vi_int(meters)} mét"

    text = re.sub(r"\b([12])m(\d{1,2})?\b", _height, text, flags=re.IGNORECASE)

    # 52kg -> năm mươi hai cân
    text = re.sub(r"\b(\d{1,3})\s*kg\b", lambda m: f"{read_vi_int(int(m.group(1)))} cân", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(\d{1,4})\s*ml\b", lambda m: f"{read_vi_int(int(m.group(1)))} mi li lít", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(\d{1,4})\s*cm\b", lambda m: f"{read_vi_int(int(m.group(1)))} xăng ti mét", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(\d{1,3})\s*%", lambda m: f"{read_vi_int(int(m.group(1)))} phần trăm", text)

    # Ranges like 1–2 or 2-4
    text = re.sub(
        r"\b(\d{1,3})\s*[–\-]\s*(\d{1,3})\b",
        lambda m: f"{read_vi_int(int(m.group(1)))} đến {read_vi_int(int(m.group(2)))}",
        text,
    )

    # Thousand separators like 1.000 -> một nghìn
    def _sep_num(m: re.Match[str]) -> str:
        return read_vi_int(int(m.group(1).replace(".", "")))

    text = re.sub(r"\b(\d{1,3}(?:\.\d{3})+)\b", _sep_num, text)

    # Remaining standalone small integers (0-9999)
    text = re.sub(r"\b(\d{1,4})\b", lambda m: read_vi_int(int(m.group(1))), text)
    return text


def normalize_for_tts(text: str, rules: list[dict[str, Any]], auto_numbers: bool = True) -> str:
    out = text.strip()
    # Apply custom rules first (so brand names like TOPGIA or HCM get replaced cleanly)
    for r in rules:
        if not r.get("enabled", 1):
            continue
        pat = (r.get("pattern") or "").strip()
        if not pat:
            continue
        repl = r.get("replacement") or ""
        try:
            if r.get("is_regex"):
                out = re.sub(pat, repl, out, flags=re.IGNORECASE)
            else:
                # Word boundary aware when pattern is alphanumeric
                if re.fullmatch(r"[0-9A-Za-zÀ-ỹ\s]+", pat):
                    out = re.sub(rf"(?<!\w){re.escape(pat)}(?!\w)", repl, out, flags=re.IGNORECASE)
                else:
                    out = re.sub(re.escape(pat), repl, out, flags=re.IGNORECASE)
        except re.error:
            continue

    if auto_numbers:
        out = _expand_vietnamese_numbers(out)

    # Clean stray symbols that cause awkward pauses in TTS
    out = re.sub(r"[•|#*_`~^]", " ", out)
    out = out.replace("/", " hoặc ")
    out = out.replace("&", " và ")
    out = out.replace("+", " cộng ")
    out = re.sub(r"\s+([,.!?])", r"\1", out)
    out = re.sub(r"\s{2,}", " ", out).strip()
    return out


def split_into_sentence_chunks(text: str, min_words: int = 7, max_words: int = 24) -> list[str]:
    """Split a script block into short, natural 3–6 second spoken chunks for graceful interruption."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    # Split on sentence punctuation (keep punctuation)
    raw_sentences = re.split(r"(?<=[.!?…])\s+", cleaned)
    pieces: list[str] = []
    for s in raw_sentences:
        s = s.strip()
        if not s:
            continue
        words = s.split()
        if len(words) <= max_words:
            pieces.append(s)
        else:
            # Break long sentence at commas/semicolons first
            clauses = re.split(r"(?<=[,;:])\s+", s)
            buf = ""
            for c in clauses:
                cand = f"{buf} {c}".strip() if buf else c
                if len(cand.split()) <= max_words:
                    buf = cand
                else:
                    if buf:
                        pieces.append(buf)
                    # Hard-split still-too-long clause
                    cw = c.split()
                    while len(cw) > max_words:
                        pieces.append(" ".join(cw[:max_words]))
                        cw = cw[max_words:]
                    buf = " ".join(cw)
            if buf:
                pieces.append(buf)

    # Merge very short trailing/adjacent chunks
    merged: list[str] = []
    for p in pieces:
        if merged and len(merged[-1].split()) < min_words and len(merged[-1].split()) + len(p.split()) <= max_words + 4:
            merged[-1] = f"{merged[-1]} {p}"
        else:
            merged.append(p)
    if len(merged) > 1 and len(merged[-1].split()) < max(4, min_words - 2):
        merged[-2] = f"{merged[-2]} {merged[-1]}"
        merged.pop()
    return merged


def _vectorize(text: str) -> Counter[str]:
    norm = strip_diacritics(text).lower()
    norm = re.sub(r"[^a-z0-9\s]", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    vec: Counter[str] = Counter()
    words = norm.split()
    for w in words:
        vec[f"w:{w}"] += 2.0
    for i in range(len(words) - 1):
        vec[f"b:{words[i]}_{words[i+1]}"] += 3.0
    compact = f" {norm} "
    for i in range(len(compact) - 2):
        vec[f"c:{compact[i:i+3]}"] += 0.6
    return vec


def _cosine(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[k] * b[k] for k in a.keys() & b.keys())
    if dot == 0.0:
        return 0.0
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def match_faq(comment: str, faqs: list[dict[str, Any]], threshold: float = 0.62) -> tuple[dict[str, Any] | None, float]:
    """Zero-token local Vietnamese FAQ matcher using keywords + word/bigram/trigram cosine."""
    norm_c = strip_diacritics(comment).lower()
    norm_c = re.sub(r"[^a-z0-9\s]", " ", norm_c)
    norm_c = re.sub(r"\s+", " ", norm_c).strip()
    if not norm_c:
        return None, 0.0
    c_vec = _vectorize(norm_c)

    best_faq: dict[str, Any] | None = None
    best_score = 0.0
    for faq in faqs:
        if not faq.get("enabled", 1):
            continue
        score = 0.0
        # 1. Exact/substring keyword matching
        kws = [strip_diacritics(k).lower().strip() for k in (faq.get("keywords") or "").split(",") if k.strip()]
        kw_hits = 0
        for kw in kws:
            if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", norm_c):
                kw_hits += 1
        if kw_hits >= 2:
            score = max(score, 0.92)
        elif kw_hits == 1:
            # Stronger weight for short direct questions ("giá sao e", "có fs k")
            score = max(score, 0.80 if len(norm_c.split()) <= 8 else 0.68)

        # 2. Sample questions cosine similarity
        samples = [s.strip() for s in (faq.get("samples") or "").splitlines() if s.strip()]
        for s in samples:
            sim = _cosine(c_vec, _vectorize(s))
            score = max(score, sim)

        if score > best_score:
            best_score = score
            best_faq = faq

    if best_faq and best_score >= threshold:
        return best_faq, round(best_score, 3)
    return None, round(best_score, 3)


def render_faq_template(template: str, nickname: str, product: dict[str, Any] | None) -> str:
    p = product or {}
    call_name = format_call_name(nickname)
    clean_nick = sanitize_nickname(nickname)
    values = {
        "call_name": call_name,
        "nickname": clean_nick,
        "product_name": p.get("short_name") or p.get("name") or "sản phẩm này",
        "sale_price": p.get("sale_price") or "ưu đãi trong giỏ hàng",
        "original_price": p.get("original_price") or "",
        "cart_index": str(p.get("cart_index") or 1),
    }
    out = template
    for k, v in values.items():
        out = out.replace("{" + k + "}", v)
    return re.sub(r"\s{2,}", " ", out).strip()


def estimate_speech_seconds(text: str) -> float:
    words = len((text or "").split())
    return round(max(1.8, min(14.0, words / 2.85 + 0.35)), 2)
