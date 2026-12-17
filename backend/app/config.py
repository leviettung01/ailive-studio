from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
load_dotenv(ROOT_DIR / ".env")

DATA_DIR = ROOT_DIR / "data"
MEDIA_DIR = DATA_DIR / "media"
VOICES_DIR = DATA_DIR / "voices"
MUSIC_DIR = DATA_DIR / "music"
AUDIO_SCRIPTS_DIR = DATA_DIR / "audio_scripts"
CACHE_DIR = DATA_DIR / "cache"
LOGS_DIR = DATA_DIR / "logs"
DB_PATH = DATA_DIR / "ailive.db"
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

for _d in (DATA_DIR, MEDIA_DIR, VOICES_DIR, MUSIC_DIR, AUDIO_SCRIPTS_DIR, CACHE_DIR, LOGS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

VND_PER_USD = 25_500

# Pricing in USD per 1M tokens (late-2026 reference)
LLM_PRESETS: dict[str, dict[str, Any]] = {
    "deepseek": {
        "label": "DeepSeek V4.1-Flash (Off-peak tối VN siêu rẻ)",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-flash",
        "input_per_m": 0.15,
        "cached_input_per_m": 0.003,
        "output_per_m": 0.60,
        "peak_multiplier": 2.0,
        "note": "Giờ peak T2–T6: 08:00–11:00 & 13:00–17:00 giờ VN (×2). Buổi tối 19:00–23:00 là off-peak!",
    },
    "openai_nano": {
        "label": "OpenAI GPT-5 Nano",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-5-nano",
        "input_per_m": 0.05,
        "cached_input_per_m": 0.0125,
        "output_per_m": 0.40,
        "peak_multiplier": 1.0,
        "note": "Nhanh, rất rẻ, phù hợp gom batch comment độ trễ thấp.",
    },
    "gemini_31_lite": {
        "label": "Google Gemini 3.1 Flash-Lite",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-3.1-flash-lite",
        "input_per_m": 0.25,
        "cached_input_per_m": 0.0625,
        "output_per_m": 1.50,
        "peak_multiplier": 1.0,
        "note": "Tiếng Việt tự nhiên, chất lượng sinh kịch bản tốt.",
    },
    "gemini_25_lite": {
        "label": "Google Gemini 2.5 Flash-Lite",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-2.5-flash-lite",
        "input_per_m": 0.10,
        "cached_input_per_m": 0.025,
        "output_per_m": 0.40,
        "peak_multiplier": 1.0,
        "note": "Tiếng Việt mượt, cân bằng giá và chất lượng.",
    },
    "custom": {
        "label": "Custom OpenAI-Compatible (Ollama / OpenRouter)",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen3:8b",
        "input_per_m": 0.0,
        "cached_input_per_m": 0.0,
        "output_per_m": 0.0,
        "peak_multiplier": 1.0,
        "note": "Dùng với mọi endpoint chuẩn OpenAI (không khuyến nghị chạy local cùng RTX 3060 lúc live).",
    },
}

DEFAULT_SETTINGS: dict[str, Any] = {
    "llm_provider": os.getenv("LLM_PROVIDER", "deepseek"),
    "llm_base_url": os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1"),
    "llm_model": os.getenv("LLM_MODEL", "deepseek-flash"),
    "llm_api_key": os.getenv("LLM_API_KEY", ""),
    "llm_max_tokens": 180,
    "llm_temperature": 0.75,
    "llm_timeout_sec": 6.0,
    "host_name": "Em Linh",
    "shop_name": "Shop Chính Hãng",
    "host_persona": "Thân thiện, nhiệt tình, nói chuyện tự nhiên như người live thật, xưng em gọi anh chị/cả nhà, câu ngắn gọn dễ nghe, không lặp từ.",
    "avatar_mode": os.getenv("AVATAR_MODE", "browser_demo"),  # browser_demo | livetalking
    "livetalking_url": os.getenv("LIVETALKING_URL", "http://127.0.0.1:8010"),
    "livetalking_api_key": "",
    "livetalking_model": "ultralight",  # ultralight | musetalk | wav2lip
    "livetalking_avatar_id": "host_main",
    "livetalking_drive_mode": "humanaudio",  # humanaudio | human_echo
    "livetalking_actions": [
        {"audiotype": 0, "label": "Nói mặc định"},
        {"audiotype": 1, "label": "Nghỉ / Idle"},
        {"audiotype": 2, "label": "Cầm sản phẩm"},
        {"audiotype": 3, "label": "Hành động phụ"},
    ],
    "tts_engine": os.getenv("TTS_ENGINE", "edge_tts"),  # edge_tts | vieneu_http | openai_compat | mock
    "tts_url": os.getenv("TTS_URL", "http://127.0.0.1:8020"),
    "tts_api_key": "",
    "tts_voice": os.getenv("TTS_VOICE", "vi-VN-HoaiMyNeural"),
    "tts_rate": "+4%",
    "tts_ref_audio": "",
    "tts_ref_text": "",
    "tts_denoise": True,
    "audio_fade_ms": 12,
    "audio_normalize_lufs": -14.0,
    "audio_normalize_enabled": True,
    "auto_number_normalize": True,
    "prefetch_depth": 3,
    "sentence_gap_ms": 200,
    "chunk_min_words": 7,
    "chunk_max_words": 24,
    "batch_window_sec": 2.5,
    "max_batch_size": 4,
    "faq_threshold": 0.62,
    "comment_stale_sec": 35,
    "comment_dedup_sec": 20,
    "greet_joiners": True,
    "greet_cooldown_sec": 30,
    "thank_gifts": True,
    "auto_paraphrase": True,
    # --- Scope Guard, Anti-Troll & Real-World Live Ops ---
    "scope_mode": "balanced",  # strict | balanced | relaxed
    "off_topic_action": "deflect",  # deflect | ignore
    "off_topic_cooldown_sec": 45,
    "off_topic_templates": [
        "Dạ cảm ơn {call_name} đã ghé chơi với em nha. Hôm nay em tập trung lên deal {product_name} đang giảm sâu ở mã số {cart_index}, mình xem giỏ hàng ủng hộ em nhé.",
        "Hihi cảm ơn {call_name} đã trò chuyện cho vui phòng live ạ. Mình có thắc mắc gì về {product_name} cứ bình luận bên dưới để em tư vấn chi tiết nha.",
        "Dạ em xin phép tập trung hỗ trợ anh chị săn deal hôm nay nhé {call_name}. Mã số {cart_index} đang có voucher rất hời, mình bấm giỏ hàng xem thử đi ạ.",
    ],
    "ai_identity_reply": "Dạ em là trợ lý bán hàng AI của {shop_name}, luôn trực để hỗ trợ anh chị xem thông tin và săn deal {product_name} ở giỏ hàng ạ. Nếu cần nhân viên hỗ trợ đơn hàng riêng, mình nhắn tin trực tiếp cho shop nhé.",
    "complaint_reply": "Dạ em rất xin lỗi về trải nghiệm này của {call_name} ạ. Mình vui lòng nhắn trực tiếp vào hộp thư của shop kèm mã đơn và video mở kiện để đội ngũ chăm sóc khách hàng kiểm tra và hỗ trợ đổi trả ngay nhé.",
    "contact_redirect_reply": "Dạ để đảm bảo quyền lợi đổi trả và hưởng trọn voucher freeship, {call_name} vui lòng đặt trực tiếp trong giỏ hàng TikTok Shop mã số {cart_index} giúp em nhé.",
    "extra_domain_keywords": "",
    "custom_off_topic_keywords": "",
    "user_cooldown_sec": 15,
    "max_llm_calls_per_min": 12,
    "max_session_cost_usd": 0.50,
    "comments_muted": False,
    "moderation_mode": False,
    "auto_rotate_products": False,
    "auto_rotate_min": 15,
    "kb_top_k": 3,
    "quick_replies": [
        {"id": "qr1", "label": "Bấm giỏ hàng", "text": "Cả nhà ơi ai ưng rồi bấm ngay biểu tượng giỏ hàng màu cam góc trái màn hình để áp voucher và đặt sớm nhé!"},
        {"id": "qr2", "label": "Cảm ơn thả tim", "text": "Em cảm ơn cả nhà đã thả tim và chia sẻ phiên live nha, yêu mọi người rất nhiều ạ!"},
        {"id": "qr3", "label": "Sắp hết voucher", "text": "Số lượng voucher trợ giá trên phiên live còn ít lắm anh chị ơi, mình nhanh tay chốt trước khi hết mã nhé!"},
        {"id": "qr4", "label": "Chờ em 1 chút", "text": "Anh chị chờ em một chút xíu em đọc tiếp các bình luận bên dưới ngay ạ, ai cần hỏi gì cứ nhắn nhé!"},
        {"id": "qr5", "label": "Ghi nhận đơn", "text": "Dạ em thấy đơn của anh chị rồi ạ, bên em sẽ đóng gói cẩn thận và gửi đi sớm nhất có thể nha!"},
        {"id": "qr6", "label": "Hẹn gặp lại", "text": "Em sắp kết thúc phiên live này rồi, cảm ơn cả nhà đã đồng hành và hẹn gặp lại anh chị ở phiên live tiếp theo nhé!"},
    ],
    "tiktok_mode": "simulator",  # simulator | tiktok_live
    "tiktok_username": os.getenv("TIKTOK_USERNAME", ""),
    "eulerstream_api_key": os.getenv("EULERSTREAM_API_KEY", ""),
    "reply_webhook_url": "",
    "obs_host": os.getenv("OBS_HOST", "127.0.0.1"),
    "obs_port": int(os.getenv("OBS_PORT", "4455")),
    "obs_password": os.getenv("OBS_PASSWORD", ""),
    "obs_scene_name": "AILive Studio 9:16",
    "obs_source_name": "AILive Stage",
    "obs_width": 720,
    "obs_height": 1280,
    "active_media_files": [],
    "bg_music_file": "",
    "bg_music_volume": 0.04,
    "overlay": {
        "theme": "coral",  # coral | emerald | gold | minimal
        "show_marquee": True,
        "marquee_text": "FREESHIP TOÀN QUỐC  •  DEAL SHOCK HÔM NAY  •  BẤM GIỎ HÀNG NHẬN VOUCHER  •  ",
        "marquee_speed": 18,
        "show_countdown": True,
        "countdown_label": "FLASH SALE",
        "countdown_seconds": 900,
        "countdown_running": False,
        "countdown_ends_at": 0.0,
        "show_product_card": True,
        "product_card_pos": "top-right",  # top-right | mid-right | bottom-right
        "show_reply_toast": True,
        "show_captions": True,
        "show_ai_badge": True,
        "ai_badge_text": "AI HOST • Trợ lý bán hàng AI",
        "show_eq": True,
        "stage_width": 720,
        "stage_height": 1280,
        "transparent_bg": False,
    },
}

SEED_PRODUCT: dict[str, Any] = {
    "name": "Thùng 6 Bịch Khăn Giấy Rút Đáy 4 Lớp TOPGIA Tiểu Hạ",
    "short_name": "Khăn giấy rút đáy TOPGIA",
    "cart_index": 1,
    "original_price": "189.000đ",
    "sale_price": "119.000đ",
    "voucher_note": "Áp voucher live giảm thêm, chỉ từ 99k–119k",
    "badge": "BÁN CHẠY #1",
    "usp": "1 thùng 6 bịch x 1.000 tờ (tổng 6.000 tờ), 4 lớp dày dặn không bở, 100% bột gỗ nguyên sinh an toàn cho da nhạy cảm và trẻ nhỏ, tặng kèm 2 móc treo tường tiện lợi.",
    "specs": "Quy cách: Thùng 6 bịch rút đáy | Số lớp: 4 lớp | Số tờ: 1.000 tờ/bịch (250 rút) | Chất liệu: 100% bột gỗ tự nhiên, không chất tẩy trắng huỳnh quang | Quà tặng: 2 móc treo dán tường.",
    "description": "Khăn giấy rút đáy treo tường TOPGIA dòng Tiểu Hạ phiên bản 4 lớp siêu mềm mịn, dai tự nhiên, thấm hút tốt, gặp nước không mủn bụi giấy. Thiết kế rút đáy thông minh kèm 2 móc treo giúp tiết kiệm diện tích ở bếp, bàn làm việc, phòng khách, phòng tắm. Phù hợp cho cả gia đình, mẹ bỉm, dân văn phòng và quán ăn. Mua 1 thùng dùng thoải mái 2 đến 3 tháng cực kỳ tiết kiệm.",
    "shipping_policy": "Nội thành Hà Nội và TP.HCM giao 1–2 ngày, các tỉnh khác 2–4 ngày. Hỗ trợ Freeship theo voucher TikTok Shop trong giỏ hàng.",
    "return_policy": "Đổi trả miễn phí trong 15 ngày nếu lỗi nhà sản xuất, rách vỏ hoặc giao thiếu hàng. Anh chị nhớ quay video mở kiện giúp shop nhé.",
    "target_audience": "Gia đình, mẹ bỉm sữa, sinh viên, dân văn phòng thích gọn gàng và tiết kiệm",
    "tone": "Nhiệt tình, gần gũi, dễ nghe, giọng miền Nam hoặc Bắc tự nhiên",
    "is_pinned": 1,
}

SEED_FAQS: list[dict[str, Any]] = [
    {
        "title": "Hỏi giá sản phẩm",
        "keywords": "giá,bao nhiêu,bn,bao nhiu,giá sao,nhiêu tiền,nhiu tiền,bnh",
        "samples": "Giá sao e\nBao nhiêu tiền một thùng\nCái này bn ạ\nCho em xin giá",
        "spoken_reply": "Dạ giá niêm yết {sale_price}, còn tùy voucher trên tài khoản của mình nữa ạ. {call_name} bấm thẳng vào giỏ hàng góc trái màn hình xem giá cuối tốt nhất nhé.",
        "text_reply": "Dạ {call_name} giá khoảng {sale_price} (tùy voucher tài khoản), mình bấm giỏ hàng góc trái xem giá ưu đãi nhất ạ!",
        "priority": 1,
        "cache_audio": 1,
    },
    {
        "title": "Hỏi phí ship / Freeship",
        "keywords": "freeship,free ship,miễn ship,miễn phí vận chuyển,ship bao nhiêu,phí ship,fs",
        "samples": "Có freeship không shop\nPhí ship sao ạ\nĐược miễn ship không e\nCó fs k",
        "spoken_reply": "Dạ trên phiên live đang có mã miễn phí vận chuyển của TikTok Shop ạ. {call_name} nhớ bấm lưu mã freeship ngay trong giỏ hàng trước khi thanh toán nha.",
        "text_reply": "Dạ {call_name} có hỗ trợ mã freeship trong giỏ hàng TikTok Shop, mình nhớ áp voucher trước khi đặt ạ!",
        "priority": 1,
        "cache_audio": 1,
    },
    {
        "title": "Thời gian giao hàng Hà Nội / HCM",
        "keywords": "hà nội,hn,sài gòn,hcm,tphcm,bao lâu,mấy ngày,giao nhanh",
        "samples": "Ship hà nội bao lâu e\nGiao hcm mấy ngày tới\nBao lâu nhận được hàng ạ\nỞ Sài Gòn mấy hôm có",
        "spoken_reply": "Dạ nội thành Hà Nội và thành phố Hồ Chí Minh giao khoảng một đến hai ngày thôi ạ. Các tỉnh khác tầm hai đến bốn ngày là {call_name} nhận được ngay.",
        "text_reply": "Dạ {call_name} nội thành HN/HCM khoảng 1–2 ngày, các tỉnh khác 2–4 ngày nhận hàng ạ!",
        "priority": 1,
        "cache_audio": 1,
    },
    {
        "title": "Chính sách đổi trả / kiểm hàng",
        "keywords": "đổi trả,bảo hành,kiểm tra hàng,đồng kiểm,lỗi,rách,thiếu",
        "samples": "Có được kiểm tra hàng không\nLỗi có đổi trả không shop\nGiao thiếu thì sao ạ",
        "spoken_reply": "Dạ bên em hỗ trợ đổi trả miễn phí trong mười lăm ngày nếu hàng lỗi, rách hoặc giao thiếu. Khi nhận hàng {call_name} nhớ quay lại video mở kiện để shop hỗ trợ nhanh nhất nhé.",
        "text_reply": "Dạ {call_name} đổi trả miễn phí 15 ngày nếu lỗi/thiếu hàng, mình quay video lúc mở kiện giúp shop nhé!",
        "priority": 1,
        "cache_audio": 1,
    },
    {
        "title": "Chất lượng / thành phần / an toàn",
        "keywords": "chất liệu,thành phần,an toàn,trẻ em,em bé,mẹ bỉm,bụi giấy,mấy lớp,bở",
        "samples": "Giấy có bụi không e\nDùng cho em bé được không\nMấy lớp vậy shop\nCó dày không ạ",
        "spoken_reply": "Dạ mẫu này dày bốn lớp, làm từ một trăm phần trăm bột gỗ tự nhiên, không bụi giấy, mềm mịn nên dùng rất êm cho cả da nhạy cảm và trẻ nhỏ luôn nha {call_name}.",
        "text_reply": "Dạ {call_name} giấy 4 lớp, 100% bột gỗ tự nhiên, mềm dai không bụi giấy, dùng an toàn cho da nhạy cảm và bé ạ!",
        "priority": 1,
        "cache_audio": 1,
    },
    {
        "title": "Quà tặng kèm / quy cách thùng",
        "keywords": "tặng,móc treo,mấy bịch,bao nhiêu tờ,quy cách,1 thùng,một thùng",
        "samples": "Có tặng móc treo không\nMột thùng mấy bịch ạ\nBao nhiêu tờ một bịch e",
        "spoken_reply": "Dạ một thùng gồm sáu bịch rút đáy, mỗi bịch một nghìn tờ, tổng sáu nghìn tờ dùng hai đến ba tháng luôn ạ. Hôm nay đặt nguyên thùng em tặng kèm thêm hai móc treo dán tường nữa nha {call_name}.",
        "text_reply": "Dạ {call_name} 1 thùng 6 bịch x 1.000 tờ (tổng 6.000 tờ), tặng kèm 2 móc treo dán tường tiện lợi ạ!",
        "priority": 1,
        "cache_audio": 1,
    },
    {
        "title": "Cách đặt hàng / chốt đơn",
        "keywords": "chốt đơn,cách đặt,mua sao,mua kiểu gì,đặt ở đâu,link mua,giỏ hàng",
        "samples": "Chốt đơn sao shop\nCho chị 1 thùng\nMua ở đâu vậy em\nBấm đâu để đặt",
        "spoken_reply": "Dạ cảm ơn {call_name} đã chốt đơn nha. Mình bấm vào biểu tượng giỏ hàng màu cam góc trái màn hình, chọn đúng mã số {cart_index} rồi chọn phân loại và bấm mua ngay để giữ voucher ạ.",
        "text_reply": "Dạ {call_name} bấm giỏ hàng góc trái chọn mã số {cart_index} để đặt giữ ưu đãi ngay nha!",
        "priority": 0,
        "cache_audio": 1,
    },
    {
        "title": "Hỏi còn hàng / hết sale",
        "keywords": "còn hàng,còn không,còn k,hết hàng,sẵn hàng",
        "samples": "Còn hàng không shop\nMã này còn k e\nCó sẵn không ạ",
        "spoken_reply": "Dạ hàng hiện vẫn đang sẵn kho và còn ưu đãi trên live ạ. {call_name} đặt sớm trong giỏ hàng để bên em đóng gói gửi đi luôn trong ngày nhé.",
        "text_reply": "Dạ {call_name} hàng vẫn đang sẵn kho, mình đặt sớm để shop đóng đơn đi trong ngày ạ!",
        "priority": 1,
        "cache_audio": 1,
    },
]

SEED_PRONUNCIATIONS: list[tuple[str, str, int, str]] = [
    ("TOPGIA", "Tốp Gia", 0, "Tên thương hiệu"),
    ("VTG", "Vê Tê Gờ", 0, "Mã quy chuẩn"),
    ("fs", "phờ ri síp", 0, "Viết tắt freeship"),
    ("freeship", "phờ ri síp", 0, "Tiếng Anh phổ biến"),
    ("voucher", "vau chờ", 0, "Tiếng Anh phổ biến"),
    ("deal", "điu", 0, "Tiếng Anh phổ biến"),
    ("sale", "sêu", 0, "Tiếng Anh phổ biến"),
    ("flash sale", "phờ lát sêu", 0, "Tiếng Anh phổ biến"),
    ("livestream", "lai chim", 0, "Hoặc giữ nguyên nếu VieNeu đọc chuẩn"),
    ("sz", "sai", 0, "Viết tắt size"),
    ("size", "sai", 0, "Tiếng Anh phổ biến"),
    ("combo", "com bô", 0, "Tiếng Anh phổ biến"),
    ("feedback", "phít bách", 0, "Tiếng Anh phổ biến"),
    ("cmt", "bình luận", 0, "Viết tắt comment"),
    ("ib", "nhắn tin", 0, "Viết tắt inbox"),
    ("inbox", "nhắn tin", 0, "Tiếng Anh phổ biến"),
    ("sp", "sản phẩm", 0, "Viết tắt"),
    ("TP.HCM", "thành phố Hồ Chí Minh", 0, "Địa danh"),
    ("HCM", "thành phố Hồ Chí Minh", 0, "Địa danh"),
    ("HN", "Hà Nội", 0, "Địa danh"),
]

SEED_BANNED_WORDS: list[tuple[str, str, str, str]] = [
    ("zalo", "replace", "nhắn tin qua giỏ hàng TikTok", "Điều hướng ngoài sàn"),
    ("sđt", "replace", "kênh hỗ trợ trên TikTok", "Điều hướng ngoài sàn"),
    ("số điện thoại", "replace", "kênh hỗ trợ trên TikTok", "Điều hướng ngoài sàn"),
    ("shopee", "replace", "giỏ hàng tại đây", "Nhắc sàn đối thủ"),
    ("lazada", "replace", "giỏ hàng tại đây", "Nhắc sàn đối thủ"),
    ("facebook", "replace", "kênh chính thức tại đây", "Điều hướng ngoài sàn"),
    ("chuyển khoản riêng", "block", "", "Giao dịch ngoài sàn"),
    ("chữa khỏi 100%", "replace", "hỗ trợ cải thiện hiệu quả", "Cam kết y tế tuyệt đối"),
    ("trị dứt điểm", "replace", "hỗ trợ giảm rõ rệt", "Cam kết y tế tuyệt đối"),
    ("cam kết 100%", "replace", "chất lượng được nhiều khách tin dùng", "Khẳng định tuyệt đối"),
    ("rẻ nhất thị trường", "replace", "giá cực kỳ hời trên phiên live", "So sánh tuyệt đối"),
    ("tốt nhất thế giới", "replace", "chất lượng rất cao", "So sánh tuyệt đối"),
]

SEED_PERSONAS: list[dict[str, Any]] = [
    {
        "name": "Năng lượng Flash Sale",
        "host_name": "Em Linh",
        "style": "Nhiệt tình, năng lượng cao, nhấn mạnh ưu đãi voucher và sự tiện lợi, nói câu ngắn gọn bắt tai như MC livestream TikTok chuyên nghiệp, xưng em gọi anh chị hoặc cả nhà.",
        "is_active": 1,
    },
    {
        "name": "Tư vấn nhẹ nhàng (Gia đình)",
        "host_name": "Em Thảo",
        "style": "Ấm áp, gần gũi, chân thành như người nhà chia sẻ kinh nghiệm mua sắm, ưu tiên giải thích độ an toàn và tiết kiệm cho mẹ bỉm và gia đình, không thúc ép quá gắt.",
        "is_active": 0,
    },
    {
        "name": "Chuyên gia uy tín",
        "host_name": "Minh Anh",
        "style": "Lịch sự, rõ ràng, giải thích kỹ thành phần, thông số, quy cách và chính sách bảo hành một cách khách quan, tạo sự tin tưởng cho khách mua kỹ tính.",
        "is_active": 0,
    },
]

SEED_ANNOUNCEMENTS: list[dict[str, Any]] = [
    {
        "title": "Nhắc thả tim & follow",
        "content": "Anh chị đang xem live nhớ bấm theo dõi kênh và thả tim giúp em để không bỏ lỡ những khung giờ săn deal hời nhất nhé.",
        "interval_min": 10,
        "priority": 2,
        "enabled": 1,
    },
    {
        "title": "Nhắc lưu voucher Freeship",
        "content": "Mẹo nhỏ cho cả nhà nè: trước khi bấm mua hàng, mình nhớ vào giỏ hàng lưu hết mã miễn phí vận chuyển và mã giảm giá của TikTok Shop để được giá tốt nhất nha.",
        "interval_min": 12,
        "priority": 2,
        "enabled": 1,
    },
    {
        "title": "Nhắc chính sách đổi trả",
        "content": "Cả nhà mua hàng trên kênh cứ yên tâm nhé, bên em luôn hỗ trợ đổi trả miễn phí mười lăm ngày nếu có lỗi từ nhà sản xuất hoặc thiếu hàng.",
        "interval_min": 15,
        "priority": 2,
        "enabled": 0,
    },
]
