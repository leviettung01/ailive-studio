# Hướng dẫn cài đặt trên máy Live (RTX 3060 12 GB + 32 GB RAM)

Tài liệu này tối ưu riêng cho máy chạy Windows 11 có **RTX 3060 12 GB, CPU i5-12400F, RAM 32 GB** (trống ít nhất **60–80 GB** trên ổ SSD cài WSL2/dữ liệu).

---

## Kiến trúc khuyến nghị trên máy RTX 3060

| Thành phần | Chạy ở đâu | Cổng | Tài nguyên tiêu thụ |
| :--- | :--- | :---: | :--- |
| **AILive Studio** (Web UI + Brain + OBS) | Windows 11 (`start.bat`) | `8765` | ~200 MB RAM, 0 VRAM |
| **VieNeu-TTS v3 Turbo** (Voice Clone Việt) | WSL2 Ubuntu (ONNX INT8 **CPU**) | `8020` | ~1.5 GB RAM, **0 VRAM** *(RTF ≈ 0.35)* |
| **LiveTalking** (`--model ultralight`) | WSL2 Ubuntu (**GPU CUDA**) | `8010` | ~12 GB RAM *(video 720p 3p)*, ~2.5–4 GB VRAM |
| **OBS Studio + TikTok LIVE Studio** | Windows 11 | `4455` | ~2 GB RAM, ~1.5–2.5 GB VRAM |
| **LLM** (`deepseek-flash` / `gpt-5-nano`) | Cloud API | HTTPS | **0 VRAM** (~$0.02–$0.08/phiên 4h) |

> **Tổng tải dự kiến:** ~16–18 GB / 32 GB RAM và ~4.5–6.5 GB / 12 GB VRAM — còn rất nhiều khoảng trống để chạy 4–8 tiếng liên tục không khựng!

---

## Phần A: Chuyển repo & dữ liệu từ máy code sang máy Live

1. Trên **máy code**:
   - Đảm bảo đã chạy `cd frontend && npm run build` (tạo thư mục `frontend/dist`).
   - Vào tab **Cài đặt → Xuất cấu hình (.json)** để lấy toàn bộ sản phẩm, kịch bản, FAQ, từ điển phát âm, từ cấm.
2. Clone repo từ GitHub trên máy Live (hoặc nén thư mục `ailive-studio` bỏ qua `frontend/node_modules` và `backend/.venv`):
   ```powershell
   git clone https://github.com/leviettung01/ailive-studio.git
   ```
3. **Mẹo:** Nếu chép kèm thư mục `frontend\dist` (qua USB/zip), máy Live **không cần cài Node.js**. Nếu `git clone` trực tiếp từ GitHub, cài thêm **Node.js LTS** bên dưới để `install_windows.bat` tự build giao diện.

---

## Phần B: Cài phần mềm nền trên Windows 11 (máy Live)

Mở **PowerShell (Run as Administrator)** và chạy:

```powershell
# 1. Cài WSL2 Ubuntu (xong sẽ yêu cầu khởi động lại máy)
wsl --install -d Ubuntu

# 2. Cài Python 3.11, Node.js LTS, Git, FFmpeg, OBS Studio
winget install Python.Python.3.11
winget install OpenJS.NodeJS.LTS
winget install Git.Git
winget install Gyan.FFmpeg
winget install OBSProject.OBSStudio
```

- Cập nhật **NVIDIA Game Ready / Studio Driver** mới nhất trên Windows (WSL2 sẽ tự nhận GPU qua driver này — **không** cài driver NVIDIA bên trong Ubuntu!).
- Cài **TikTok LIVE Studio** từ trang chủ TikTok.

---

## Phần C: Cài AILive Studio (phía Windows)

Mở Command Prompt tại thư mục `ailive-studio`:

```bat
setup\install_windows.bat
```
Khi được hỏi *"Ban co muon cai goi TikTokLive?"*, bấm **`y`** để cài khả năng đọc comment kênh TikTok thật.

Chạy `start.bat` để kiểm tra giao diện mở tại `http://127.0.0.1:8765`, sau đó vào **Cài đặt → Nhập cấu hình (.json)** đã xuất từ máy code và điền **API Key LLM** (vd DeepSeek).

---

## Phần D: Cài GPU Stack trong WSL2 Ubuntu (RTX 3060)

Mở ứng dụng **Ubuntu** (WSL2), di chuyển vào thư mục `ailive-studio` (nên chép riêng vào `~/ailive-studio` để tốc độ đọc ổ đĩa Linux nhanh hơn `/mnt/c` hoặc `/mnt/d`):

```bash
cp -r /mnt/c/ailive-studio ~/ailive-studio
cd ~/ailive-studio

# Cài LiveTalking + Ultralight-Digital-Human + VieNeu-TTS
bash setup/install_wsl_gpu.sh
```

> **Kiểm tra nhanh GPU trong WSL2:** chạy `nvidia-smi` — phải thấy dòng `NVIDIA GeForce RTX 3060 ... 12288MiB`.

*(Nếu WSL2 báo giới hạn RAM 16 GB mặc định của Windows, tạo file `C:\Users\<TenUser>\.wslconfig` với nội dung sau rồi chạy `wsl --shutdown`:)*
```ini
[wsl2]
memory=22GB
processors=10
swap=8GB
```

---

## Phần E: Chuẩn hóa video & Train Avatar 3–5 phút (làm 1 lần cho mỗi host)

1. Đọc kỹ [RECORDING_GUIDE.md](RECORDING_GUIDE.md) để quay video gốc đạt chuẩn.
2. Chép file `host.mp4` vào `~/ailive-studio/data/media/` rồi chạy:

```bash
cd ~/ailive-studio
bash setup/train_ultralight.sh data/media/host.mp4 host_main
```

3. Script sẽ tự:
   - Chuyển video sang **`720×1280 @ 25 FPS`** và kiểm tra RAM ước tính.
   - Tách mẫu giọng **6 giây** tại `data/voices/voice_host_main.wav` (hãy copy file này sang `data\voices\` bên Windows nếu chạy UI trên Windows!).
   - In ra 3 lệnh ngắn để chạy `process.py` và `train.py` của `Ultralight-Digital-Human` (~15–45 phút trên RTX 3060), sau đó đặt thư mục avatar vào `external/LiveTalking/data/avatars/host_main`.

> **Muốn test nhanh không cần chờ train?** Có thể tải model `wav2lip256` theo README của `lipku/LiveTalking` (chạy ~60 FPS trên RTX 3060) và truyền `wav2lip` ở Bước F.

---

## Phần F: Bật phiên Live hoàn chỉnh

1. **Trong cửa sổ WSL2 Ubuntu**, bật VieNeu-TTS + LiveTalking:
   ```bash
   cd ~/ailive-studio
   bash setup/run_gpu_services.sh host_main ultralight 8
   ```
   Chờ thấy cả 2 dịch vụ báo sẵn sàng (`8020` và `8010`).

2. **Trên Windows**, chạy **`start.bat`** để mở AILive Studio (`http://127.0.0.1:8765`):
   - Tab **Cài đặt**:
     - Chế độ hình ảnh: **`LiveTalking Real-time`** (`http://127.0.0.1:8010`). Bấm **Ping LiveTalking** → phải báo ONLINE.
   - Tab **Avatar & Giọng**:
     - TTS Engine: **`VieNeu-TTS v3 Turbo`** (`http://127.0.0.1:8020`).
     - Chọn file giọng mẫu `.wav` 6 giây. Bấm **Nghe thử** để kiểm tra giọng clone!

3. **Kết nối OBS Studio → TikTok LIVE Studio:**
   - Mở **OBS Studio** → **Settings → Video**: đặt *Base* và *Output Resolution* là **`720x1280`**, FPS **`30`** (hoặc `25`).
   - Vào **Tools → WebSocket Server Settings** → tick **Enable WebSocket server** (cổng `4455`), đặt mật khẩu (nếu muốn).
   - Quay lại AILive Studio → tab **OBS & TikTok** → bấm **Kết nối OBS** → bấm **1-Click tạo Scene AI Live**.
   - Bấm **Bật VirtualCam** ngay trên giao diện AILive Studio.
   - Mở **TikTok LIVE Studio** → chọn Camera nguồn là **`OBS Virtual Camera`** → chọn nguồn âm thanh từ OBS (có thể dùng *VB-Cable* ảo để đưa riêng tiếng từ Browser Source vào TikTok LIVE Studio, tránh lọt tiếng Windows).
   - *(Quan trọng)* Trong AILive Studio tab **Phòng Live**, **giữ tắt tiếng (mute)** ở khung preview nhỏ vì OBS `/stage` đã tự phát âm thanh — tránh bị vọng 2 tiếng!

4. **Lên sóng:**
   - Tab **OBS & TikTok**: chọn `TikTokLive`, nhập `@username` kênh đang live, bấm **Kết nối TikTok**.
   - Bấm **Bắt đầu Live** ở góc trên bên phải!

---

## Xử lý sự cố thường gặp

| Lỗi gặp phải | Nguyên nhân & Cách sửa |
| :--- | :--- |
| **Bị vọng 2 tiếng (echo)** | Đang bật loa ở cả preview dashboard lẫn OBS `/stage`. Bấm nút tắt loa ở góc dưới khung preview trong dashboard (chỉ để OBS thu tiếng `/stage`). |
| **WSL2 không kết nối được từ Windows (`127.0.0.1:8010`)** | Kiểm tra `run_gpu_services.sh` đang chạy; nếu vẫn không được, lấy IP WSL2 bằng `hostname -I` trong Ubuntu rồi điền `http://<IP_WSL>:8010` vào tab Cài đặt. |
| **Tràn RAM / WSL2 bị kill** | Video gốc dài quá hoặc để `1080×1920`. Chuẩn hóa về `720×1280 @ 25 FPS` và cắt xuống `2.5–3.5 phút` (~12 GB RAM), tăng `memory=22GB` trong `.wslconfig`. |
| **Môi bị khựng khi dùng `musetalk`** | RTX 3060 yếu hơn mức khuyến nghị (3080 Ti) của MuseTalk. Chuyển sang `ultralight` (train riêng) hoặc `wav2lip256`. |
| **OBS Browser Source màn hình đen / không tiếng** | Chuột phải vào source `AILive Stage` → Properties → tick **Control audio via OBS** → bấm **Refresh cache of current page**. Vào OBS Settings → Advanced → thử bật/tắt *Enable Browser Source Hardware Acceleration*. |
| **TikTokLive báo rate limit / không nhận comment** | Đăng ký API key miễn phí/trả phí tại `eulerstream.com` và dán vào ô *EulerStream API Key* trong tab **OBS & TikTok**. |
