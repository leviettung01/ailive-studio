# AILive Studio — Phòng Live Bán Hàng AI cho TikTok

Hệ thống điều phối livestream bán hàng AI hoàn chỉnh, có giao diện web mượt, kết nối trực tiếp **OBS Studio** (WebSocket v5 + Browser Source 9:16), tối ưu chi phí token 4 tầng, và kiến trúc **đệm trước (look-ahead prefetch)** giúp nói chuyện liên tục, chèn trả lời comment chỉ ~3–6 giây mà không bị khựng.

Thiết kế để **code/test trên máy thường không cần GPU NVIDIA** (`Browser Demo`), sau đó **chép repo sang máy RTX 3060 12 GB + 32 GB RAM** chạy lip-sync real-time (`LiveTalking` + `Ultralight-Digital-Human`) và clone giọng Việt (`VieNeu-TTS v3 Turbo`).

---

## Tính năng chính

- **Phòng Live 3 cột (Live Studio):**
  - Preview màn hình dọc **9:16** giống hệt đầu ra OBS (có khung guide *safe-zone* vùng comment TikTok và nút tắt tiếng preview tránh vọng).
  - **Hàng đợi ưu tiên & Đệm trước (`N`, `N+1`, `N+2`):** tự động sinh sẵn audio 2–3 câu phía trước trong RAM; khi có comment mới sẽ chèn mượt vào `N+1` sau khi hết câu `N` (không cắt ngang giữa chữ).
  - **Luồng Comment realtime + Giả lập test:** gắn nhãn `T1 Lọc rác`, `T2 FAQ • 0đ`, `T3 LLM`, `Vào phòng`, `Quà tặng`, kèm ô trả lời tay và bộ preset giả lập.
  - **Chèn câu nói tức thì** (chế độ *Chèn N+1* hoặc *Ngắt ngay*), chuyển sản phẩm ghim, bật/tắt overlay và đồng hồ Flash Sale đồng bộ ngay lên OBS.
- **Sản phẩm & Rolling Script Pool:**
  - Quản lý giỏ hàng (tên, giá gốc/sale, voucher, USP, thông số, mô tả chi tiết, ship, đổi trả).
  - Sinh 8–40+ đoạn kịch bản từ mô tả sản phẩm (bằng **AI** hoặc **mẫu offline 0đ**), tự động tách thành các câu ngắn **3–6 giây**.
  - Tự động **viết lại (paraphrase) chạy ngầm** theo góc độ mới khi hết vòng để nội dung luôn tươi mới, không lặp cứng.
- **Phễu 4 tầng tiết kiệm token (~95–99%):**
  - **T0:** Kịch bản rolling + cache audio đĩa (0 token khi đang live).
  - **T1:** Lọc rác/spam/icon/trùng lặp + **làm sạch nickname** (sửa lỗi `"Mia Store Store 💗"` → `"Mia Store"` và tách cứng `{nickname}` khỏi `{comment}`).
  - **T2:** Khớp FAQ cục bộ (từ khóa + cosine n-gram tiếng Việt, không cần tải model nặng) → **0 token**.
  - **T3:** Gom batch 1–4 comment + **Prompt Caching** cố định phần system prompt + catalog + từ cấm. Hỗ trợ `DeepSeek V4.1-Flash` (tự báo giờ **Off-Peak** buổi tối VN), `GPT-5 Nano`, `Gemini 3.1 / 2.5 Flash-Lite`, và bất kỳ endpoint OpenAI-compatible nào.
  - Fail-safe: nếu LLM timeout hoặc chưa nhập API key, tự động fallback giữ phiên live không bao giờ bị câm.
- **Từ điển phát âm & Luật sàn TikTok Shop:**
  - Từ điển tùy biến (`TOPGIA → Tốp Gia`, `fs → phờ ri síp`, `HN → Hà Nội`…) + tự đổi số & đơn vị (`119k`, `1m60`, `52kg`, `100%`, `1-2`).
  - Bộ lọc từ cấm (`replace` / `block`: `zalo`, `sđt`, `shopee`, `lazada`, `chữa khỏi 100%`, `chuyển khoản riêng`…).
- **Avatar & Giọng nói:**
  - Phân tích video 3–5 phút bằng `ffprobe` kèm **thanh ước tính RAM so với 32 GB** (tránh tràn RAM khi nạp `1080×1920`).
  - 1-click **chuẩn hóa `720×1280 @ 25 FPS`** và 1-click **tách mẫu giọng 6 giây `.wav`**.
  - Hỗ trợ `Edge-TTS` (nghe thật miễn phí trên máy code), `VieNeu-TTS v3 Turbo` (clone giọng Việt), `OpenAI-Compatible TTS`, và `Mock WAV`. Tự áp **fade-in/out 12 ms** + chuẩn hóa **`-14 LUFS`** loại bỏ tiếng tách/rẹt nối file.
- **OBS Studio & TikTok Live:**
  - Màn hình **OBS Browser Source** độc lập tại `/stage` (4 theme màu, chữ chạy marquee, đếm ngược, thẻ giá, toast trả lời comment, phụ đề, equalizer, nhãn minh bạch `AI HOST`, nhạc nền).
  - Kết nối **OBS WebSocket v5** (cổng `4455`): **1-click tạo Scene & Browser Source**, chuyển scene, ẩn/hiện source, bật/tắt **Virtual Camera** (để nối sang TikTok LIVE Studio), Ghi hình, Stream.
  - Kết nối **TikTokLive** (tùy chọn `EulerStream` API key), chào khách mới (có cooldown), cảm ơn tặng quà, webhook xuất text reply.
- **Chuyển máy & Lưu log:**
  - Xuất/nhập toàn bộ cấu hình + sản phẩm + kịch bản + FAQ ra 1 file `.json` (tự ẩn API key & mật khẩu).
  - Tự ghi log phiên live dạng `.jsonl` trong `data/logs/` để đối soát.

---

## Chạy nhanh trên máy code (Windows — không cần GPU NVIDIA)

Yêu cầu: **Python 3.10/3.11**, **Node.js 20+** (chỉ cần khi sửa/build UI), **FFmpeg** (`winget install Gyan.FFmpeg`).

```bat
:: 1. Cài đặt lần đầu (tự tạo backend\.venv và build frontend)
setup\install_windows.bat

:: 2. Khởi động & tự mở trình duyệt
start.bat
```

- Giao diện điều khiển: `http://127.0.0.1:8765`
- Màn hình dán vào OBS Studio (Browser Source `720×1280`): `http://127.0.0.1:8765/stage`

---

## Chuyển & cài trên máy Live (RTX 3060 12 GB + Windows 11)

Xem hướng dẫn chi tiết từng bước tại:
- **[INSTALL.md](INSTALL.md)** — Cài WSL2 Ubuntu, `LiveTalking`, `Ultralight-Digital-Human`, `VieNeu-TTS`, OBS Studio & TikTok LIVE Studio.
- **[RECORDING_GUIDE.md](RECORDING_GUIDE.md)** — Checklist quay video gốc 3–5 phút để lip-sync sắc nét, không méo tay và không bị giật khi lặp.

---

## Cấu trúc thư mục

```text
ailive-studio/
├── start.bat / start.sh        # Khởi động 1 chạm (Windows / Linux)
├── .env.example                # Mẫu biến môi trường
├── README.md / INSTALL.md / RECORDING_GUIDE.md
├── backend/
│   ├── run.py                  # Entrypoint uvicorn (port 8765)
│   ├── requirements.txt        # Thư viện Python nhẹ (chạy mọi máy)
│   ├── requirements-tiktok.txt # Gói tùy chọn TikTokLive
│   ├── app/
│   │   ├── main.py             # FastAPI REST + WebSocket + phục vụ SPA
│   │   ├── database.py         # SQLite (WAL) + seed dữ liệu mẫu + export/import
│   │   ├── config.py           # Preset LLM, bảng giá token, dữ liệu mẫu
│   │   ├── models.py           # Pydantic schemas
│   │   └── services/
│   │       ├── live_engine.py        # Hàng đợi ưu tiên, prefetch, 4-tier pipeline
│   │       ├── text_pipeline.py      # Lọc rác, FAQ matcher, chuẩn hóa TTS, từ cấm
│   │       ├── llm_client.py         # OpenAI-compatible + Prompt Cache + offline gen
│   │       ├── tts_service.py        # Edge-TTS / VieNeu / OpenAI / Mock + LUFS/fade
│   │       ├── livetalking_client.py # Adapter /offer, /humanaudio, /human, /is_speaking
│   │       ├── obs_client.py         # OBS WebSocket v5 client (pure Python)
│   │       ├── tiktok_connector.py   # TikTokLive + Simulator + webhook
│   │       ├── media_service.py      # ffprobe RAM estimator + convert 720p/25fps
│   │       └── system_info.py        # CPU / RAM / Disk / nvidia-smi
│   └── tests/test_core.py      # Pytest kiểm thử pipeline & API
├── frontend/                   # React 18 + Vite + TypeScript + Tailwind CSS
│   └── src/
│       ├── components/StageView.tsx  # Màn hình 9:16 (WebRTC + OBS overlays)
│       └── pages/                    # 7 tab điều khiển
├── services/
│   ├── tts_server.py                 # Microservice VieNeu-TTS v3 Turbo (port 8020)
│   └── requirements-vieneu.txt
├── setup/
│   ├── install_windows.bat           # Cài Windows (backend + frontend)
│   ├── install_wsl_gpu.sh            # Cài WSL2 Ubuntu (LiveTalking + Ultralight + VieNeu)
│   ├── train_ultralight.sh           # Chuẩn hóa video & hướng dẫn train avatar
│   └── run_gpu_services.sh           # Chạy song song VieNeu-TTS (8020) + LiveTalking (8010)
└── data/                             # Dữ liệu runtime (đã gitignore)
```

---

## Lưu ý tuân thủ

- Luôn bật nhãn minh bạch **`AI HOST • Trợ lý bán hàng AI`** trên màn hình OBS khi live trên TikTok Shop / Shopee Live.
- Không clone khuôn mặt/giọng nói người khác khi chưa được đồng ý bằng văn bản.
- Với nhóm hàng nhạy cảm (TPCN, sữa cho trẻ dưới 36 tháng…), nhớ tải giấy xác nhận nội dung quảng cáo lên Seller Center theo quy định pháp luật Việt Nam.
