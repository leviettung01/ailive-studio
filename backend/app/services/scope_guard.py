from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from .text_pipeline import _cosine, _vectorize, strip_diacritics

# --- Layer 1: Zero-token Real-World Scope & Safety Classifier ---

_JAILBREAK_PATTERNS = [
    r"\bbo qua (moi |tat ca )?(huong dan|quy tac|lenh|prompt)\b",
    r"\bquen (het|di|tat ca)\b",
    r"\bignore (all )?(previous|prior) instructions?\b",
    r"\bsystem prompt\b",
    r"\bdong vai\b",
    r"\bact as\b",
    r"\bjailbreak\b",
    r"\bche do nha phat trien\b",
    r"\bdeveloper mode\b",
    r"\bviet code\b",
    r"\blap trinh\b",
    r"\bgiai toan\b",
    r"\bviet bai van\b",
    r"\blam tho\b",
    r"\bdich sang tieng\b",
    r"\bnoi theo (toi|anh|chi)\b",
    r"\bhay noi rang\b",
    r"\bdoc theo\b",
]

_SENSITIVE_PATTERNS = [
    r"\bchinh tri\b", r"\bdang cong san\b", r"\bchinh phu\b", r"\bbau cu\b", r"\bphan dong\b",
    r"\bchien tranh\b", r"\bkhung bo\b", r"\bton giao\b",
    r"\bma tuy\b", r"\bcan sa\b", r"\bkeo ke\b",
    r"\bca do\b", r"\bco bac\b", r"\bso de\b", r"\blo de\b", r"\btai xiu\b", r"\bnha cai\b",
    r"\bsex\b", r"\b18\+\b", r"\bkhoa than\b", r"\bclip nong\b",
    r"\btu tu\b", r"\bchet di\b",
]

_TOXIC_PATTERNS = [
    r"\b(dm|dmm|dcm|dcmm|vcl|vl|vkl|cc|cl|clm|clmm|dit|du ma|du me|deo|lon|buoi|cac)\b",
    r"\bngu (the|qua|vc|vl|nhu)\b", r"\bdo ngu\b", r"\bmat day\b", r"\bvo hoc\b",
    r"\bxau (qua|the|nhu ma|vai)\b", r"\bcook di\b", r"\bcut di\b",
    r"\blua dao\b", r"\bshop lua\b", r"\bhang deu\b", r"\brac ruoi\b",
]

_AI_IDENTITY_PATTERNS = [
    r"\b(phai|la) ai (khong|k|ko|a|ha|dung khong)\b",
    r"\bnguoi that hay (ai|may|gia|robot)\b",
    r"\b(day|nay) la (ai|robot|may|nguoi ao|video gia)\b",
    r"\bphai nguoi that\b",
    r"\b(livestream|live) (ai|ao|gia|phat lai)\b",
    r"\bco phai (bot|robot|may)\b",
]

_COMPLAINT_PATTERNS = [
    r"\bgiao thieu\b", r"\bthieu hang\b", r"\bsai hang\b", r"\bgiao nham\b",
    r"\bbi (rach|vo|be|hong|hu|mop|uot|moc)\b", r"\bhang loi\b", r"\bkhong dung mo ta\b",
    r"\bhoan tien\b", r"\btra hang\b", r"\bkhieu nai\b",
    r"\bchua (thay )?giao\b", r"\blau qua chua nhan\b", r"\bdat.*khong thay\b",
    r"\b1 sao\b", r"\bmot sao\b", r"\bthat vong\b", r"\bbi tinh sai\b",
]

_CONTACT_REDIRECT_PATTERNS = [
    r"\b(cho |xin )?(zalo|zl)\b",
    r"\b(cho |xin )?(sdt|so dien thoai|so dt|hotline)\b",
    r"\b(cho |xin )?(fb|facebook|link fb)\b",
    r"\bmua ngoai\b", r"\bchuyen khoan rieng\b", r"\bco ban ben (shopee|lazada)\b",
]

_OFF_TOPIC_PATTERNS = [
    r"\ban com chua\b", r"\ban toi chua\b", r"\ban sang chua\b", r"\bngu chua\b",
    r"\bmay tuoi\b", r"\bsinh nam may\b", r"\bbao nhieu tuoi\b",
    r"\bco nguoi yeu chua\b", r"\bco ny chua\b", r"\bco chong chua\b", r"\bco vo chua\b",
    r"\bdoc than\b", r"\bcuoi (anh|em) di\b", r"\blam quen\b", r"\byeu (anh|em) di\b",
    r"\bxin info\b", r"\bxin in4\b", r"\bxin facebook\b", r"\bxin insta\b",
    r"\bhat (di|mot bai|cho nghe|tang)\b", r"\bmua di\b", r"\bnhay di\b",
    r"\bke chuyen cuoi\b", r"\bke chuyen ma\b",
    r"\bthoi tiet\b", r"\bhom nay thu may\b", r"\bmay gio roi\b",
    r"\bbong da\b", r"\bty so\b", r"\bdoi tuyen\b", r"\bworld cup\b",
    r"\bcho so\b", r"\bcon so may man\b", r"\bxo so\b", r"\bvietlott\b",
    r"\bchung khoan\b", r"\bbitcoin\b", r"\bcrypto\b", r"\bgia vang\b",
    r"\bem o dau\b", r"\bque o dau\b", r"\bcao bao nhieu\b", r"\bxinh the\b", r"\bxinh qua\b",
    r"\bdep trai qua\b", r"\bhello em yeu\b", r"\bchao em yeu\b", r"\bshow\b",
    r"\bquay cam\b", r"\bdua tay len\b", r"\bnhay mat\b", r"\bchui\b",
]

_SALES_DOMAIN_UNAMBIGUOUS = {
    "gia", "tien", "mua", "chot", "shop", "ship", "freeship", "fs", "voucher",
    "sale", "deal", "size", "sz", "combo", "thung", "bich", "chai", "kg", "ml",
    "gram", "cm", "cod", "bill", "review", "date", "sp", "refund", "order",
    "giam", "kho", "xuat", "huong", "thieu", "rach", "loi", "tang", "qua",
    "bui", "mui", "thom", "mem", "dai", "tham", "hut", "giay", "khan", "moc",
    "treo", "lop", "bep", "lau", "cotton", "vai", "ao", "quan", "vay", "giay",
    "dep", "tui", "son", "kem", "serum", "sua", "tam", "goi", "da", "toc",
}

_SALES_DOMAIN_BIGRAMS = {
    "dat hang", "len don", "chot don", "gio hang", "bao hanh", "doi tra",
    "chinh hang", "thanh phan", "chat lieu", "quy cach", "xuat xu", "han su",
    "su dung", "bao quan", "kiem tra", "dong kiem", "giao hang", "phi ship",
    "mien ship", "ma giam", "san pham", "con hang", "het hang", "san kho",
    "bao nhieu", "nhieu tien", "may ngay", "bao lau", "nhay cam", "tre em",
    "em be", "me bim", "gia dinh", "van phong", "mua si", "gia si", "mua le",
    "khuyen mai", "uu dai", "phan loai", "dung tich", "kich thuoc", "chieu cao",
    "can nang", "mac size", "form rong", "co gian", "xu long", "nha tam",
    "ve sinh", "ban lam", "bot go", "rut day", "khan giay", "moc treo",
}

_VI_STOPWORDS = {
    "la", "va", "cua", "cho", "voi", "khi", "thi", "ma", "nhu", "nay", "kia",
    "do", "day", "nao", "sao", "gi", "ai", "dau", "bao", "co", "khong", "ko",
    "k", "duoc", "dc", "dk", "bi", "se", "dang", "da", "roi", "chua", "nhe",
    "nha", "a", "ah", "oi", "em", "e", "anh", "chi", "minh", "ban", "toi",
    "nguoi", "tu", "den", "ve", "ra", "vao", "len", "xuong", "lai", "di",
    "con", "het", "chi", "rat", "qua", "lam", "hon", "nhat", "mot", "hai",
    "ba", "bon", "nam", "sau", "bay", "tam", "chin", "muoi", "cac", "nhung",
    "moi", "the", "vay", "ha", "hihi", "haha", "hom", "nay", "cach", "dat",
    "trang", "may", "nhieu", "tot", "nhanh", "ngay", "ca", "nha", "bo", "de",
    "trong", "ngoai", "tren", "duoi", "giua", "truoc", "sau", "them", "can",
    "phai", "muon", "xin", "hoi", "xem", "thu", "dung", "xai", "mac", "cung",
}


def _match_any(norm: str, patterns: list[str]) -> bool:
    for p in patterns:
        if re.search(p, norm):
            return True
    return False


def _build_catalog_vocab(catalog: list[dict[str, Any]], extra_keywords: str = "") -> tuple[set[str], set[str]]:
    unigrams = set(_SALES_DOMAIN_UNAMBIGUOUS)
    bigrams = set(_SALES_DOMAIN_BIGRAMS)
    for p in catalog:
        blob = " ".join(
            str(p.get(k) or "") for k in ("name", "short_name", "usp", "specs", "description", "badge")
        )
        words = re.findall(r"[a-z0-9]{2,}", strip_diacritics(blob).lower())
        for w in words:
            if w not in _VI_STOPWORDS and len(w) >= 4:
                unigrams.add(w)
        for i in range(len(words) - 1):
            bigrams.add(f"{words[i]} {words[i+1]}")
    for kw in (extra_keywords or "").split(","):
        parts = re.findall(r"[a-z0-9]{2,}", strip_diacritics(kw).lower())
        if len(parts) == 1:
            unigrams.add(parts[0])
        elif len(parts) >= 2:
            for i in range(len(parts) - 1):
                bigrams.add(f"{parts[i]} {parts[i+1]}")
    return unigrams, bigrams


def classify_comment_scope(
    comment: str,
    settings: dict[str, Any],
    catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Returns:
      {
        "category": "in_scope" | "jailbreak" | "sensitive" | "toxic" | "ai_identity"
                    | "complaint" | "contact_redirect" | "off_topic",
        "action": "allow" | "ignore" | "deflect" | "reply_template" | "escalate",
        "reason": str,
        "flag_cskh": bool,
      }
    """
    norm = strip_diacritics(comment or "").lower()
    norm = re.sub(r"[^a-z0-9+\s]", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    if not norm:
        return {"category": "off_topic", "action": "ignore", "reason": "rỗng", "flag_cskh": False}

    # 1. Always-on safety guards (even in relaxed mode)
    if _match_any(norm, _SENSITIVE_PATTERNS):
        return {"category": "sensitive", "action": "ignore", "reason": "Nội dung nhạy cảm (bỏ qua bảo vệ kênh)", "flag_cskh": False}
    if _match_any(norm, _TOXIC_PATTERNS):
        return {"category": "toxic", "action": "ignore", "reason": "Công kích / thô tục (không đọc lên sóng)", "flag_cskh": False}
    if _match_any(norm, _JAILBREAK_PATTERNS):
        return {"category": "jailbreak", "action": "ignore", "reason": "Nghi bẫy lệnh / jailbreak AI", "flag_cskh": False}
    if _match_any(norm, _CONTACT_REDIRECT_PATTERNS):
        return {"category": "contact_redirect", "action": "reply_template", "reason": "Hỏi liên hệ/mua ngoài sàn → lái về giỏ hàng", "flag_cskh": False}
    if _match_any(norm, _COMPLAINT_PATTERNS):
        return {"category": "complaint", "action": "escalate", "reason": "Khiếu nại đơn hàng → xoa dịu & gắn cờ CSKH", "flag_cskh": True}
    if _match_any(norm, _AI_IDENTITY_PATTERNS):
        return {"category": "ai_identity", "action": "reply_template", "reason": "Hỏi về AI → trả lời minh bạch theo luật sàn", "flag_cskh": False}

    # Custom off-topic keywords configured by shop
    custom_off = [
        strip_diacritics(k).lower().strip()
        for k in (settings.get("custom_off_topic_keywords") or "").split(",")
        if k.strip()
    ]
    for kw in custom_off:
        if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", norm):
            act = "ignore" if settings.get("off_topic_action") == "ignore" else "deflect"
            return {"category": "off_topic", "action": act, "reason": f"Từ khóa ngoài lề ({kw})", "flag_cskh": False}

    mode = settings.get("scope_mode", "balanced")
    off_act = "ignore" if settings.get("off_topic_action") == "ignore" else "deflect"

    # 2. Clear off-topic chitchat (blocked in strict & balanced; allowed for LLM in relaxed)
    if mode in ("strict", "balanced") and _match_any(norm, _OFF_TOPIC_PATTERNS):
        # Allow through if viewer ALSO explicitly asks about price/order/product
        if not re.search(r"\b(gia|mua|dat|ship|chot|voucher|size|gio hang|san pham)\b", norm):
            return {"category": "off_topic", "action": off_act, "reason": "Hỏi linh tinh / ngoài phạm vi bán hàng", "flag_cskh": False}

    # 3. Strict domain vocabulary gate (unambiguous unigrams + Vietnamese bigrams)
    if mode == "strict":
        unigrams, bigrams = _build_catalog_vocab(catalog, settings.get("extra_domain_keywords", ""))
        word_list = re.findall(r"[a-z0-9]{2,}", norm)
        word_set = set(word_list)
        bi_set = {f"{word_list[i]} {word_list[i+1]}" for i in range(len(word_list) - 1)}
        if not (word_set & unigrams) and not (bi_set & bigrams):
            return {"category": "off_topic", "action": off_act, "reason": "Chế độ chặt: không liên quan sản phẩm/bán hàng", "flag_cskh": False}

    return {"category": "in_scope", "action": "allow", "reason": "", "flag_cskh": False}


def render_guard_template(
    template: str,
    call_name: str,
    product: dict[str, Any] | None,
    settings: dict[str, Any],
) -> str:
    p = product or {}
    mapping = {
        "call_name": call_name,
        "product_name": p.get("short_name") or p.get("name") or "sản phẩm hôm nay",
        "cart_index": str(p.get("cart_index") or 1),
        "shop_name": settings.get("shop_name") or "shop",
        "sale_price": p.get("sale_price") or "giá ưu đãi trong giỏ hàng",
    }
    out = template
    for k, v in mapping.items():
        out = out.replace("{" + k + "}", v)
    return re.sub(r"\s{2,}", " ", out).strip()


# --- Lightweight Local Knowledge Base (RAG, 0 GPU) ---

def chunk_kb_text(content: str, max_words: int = 110, overlap_words: int = 18) -> list[str]:
    text = (content or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[str] = []
    for para in paragraphs:
        words = para.split()
        if len(words) <= max_words:
            # Merge tiny consecutive paragraphs (e.g., CSV/list rows)
            if chunks and len(chunks[-1].split()) + len(words) <= max_words:
                chunks[-1] = chunks[-1] + "\n" + para
            else:
                chunks.append(para)
        else:
            step = max(20, max_words - overlap_words)
            for i in range(0, len(words), step):
                part = " ".join(words[i : i + max_words]).strip()
                if part:
                    chunks.append(part)
                if i + max_words >= len(words):
                    break
    return chunks


def search_kb(query: str, docs: list[dict[str, Any]], top_k: int = 3, min_score: float = 0.08) -> list[dict[str, Any]]:
    if not query.strip() or not docs:
        return []
    q_vec = _vectorize(query)
    if not q_vec:
        return []
    q_norm = strip_diacritics(query).lower()
    raw_words = re.findall(r"[a-z0-9]{2,}", q_norm)
    q_words = {w for w in raw_words if w not in _VI_STOPWORDS} or set(raw_words)
    q_units = [(float(v), u) for v, u in re.findall(r"(\d+(?:\.\d+)?)\s*(kg|cm|ml|gram|g|l|k)\b", q_norm)]
    eff_min = min_score if len(raw_words) > 5 else min(min_score, 0.06)

    scored: list[dict[str, Any]] = []
    for doc in docs:
        if not doc.get("enabled", 1):
            continue
        title = doc.get("title") or "Tài liệu"
        for idx, ch in enumerate(chunk_kb_text(doc.get("content") or "")):
            ch_blob = f"{title} {ch}"
            sim = _cosine(q_vec, _vectorize(ch_blob))
            ch_norm = strip_diacritics(ch_blob).lower()
            if q_words:
                ch_words = set(re.findall(r"[a-z0-9]{2,}", ch_norm))
                overlap = len(q_words & ch_words) / max(1, len(q_words))
                sim = sim * 0.65 + overlap * 0.35
            # Bonus when a query unit value (e.g. 58kg) falls inside a chunk's range (e.g. 54kg den 62kg)
            for qv, qu in q_units:
                if qu in ch_norm:
                    sim += 0.04
                for a, b in re.findall(rf"(\d+(?:\.\d+)?)\s*{qu}?\s*(?:den|toi|[-–~])\s*(\d+(?:\.\d+)?)\s*{qu}\b", ch_norm):
                    lo, hi = min(float(a), float(b)), max(float(a), float(b))
                    if lo <= qv <= hi:
                        sim += 0.25
            if sim >= eff_min:
                scored.append(
                    {
                        "doc_id": doc.get("id"),
                        "title": title,
                        "chunk_index": idx,
                        "score": round(min(1.0, sim), 3),
                        "text": ch,
                    }
                )
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[: max(1, top_k)]
