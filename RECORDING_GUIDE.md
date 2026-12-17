# Checklist quay video gốc 3–5 phút (để Lip-sync đẹp nhất)

Chất lượng phiên live AI phụ thuộc **70% vào video gốc**. Dưới đây là bộ chuẩn rút ra trực tiếp từ thực tế chạy lip-sync 2D trên TikTok:

## 1. Thông số kỹ thuật
- **Tỷ lệ khung hình:** Dọc **9:16** (quay 1080×1920 rồi để tool tự chuẩn hóa xuống **720×1280 @ 25 FPS**).
- **Thời lượng mỗi clip:** **2.5 – 3.5 phút** (nếu quay 5 phút cũng được, nhưng 3 phút chỉ tốn ~12 GB RAM trên máy 32 GB RAM).
- **Mẹo không nhàm chán:** Quay **2–3 clip khác nhau** (clip 1: cầm giới thiệu sản phẩm; clip 2: demo công dụng; clip 3: cầm điện thoại/tương tác nhẹ). Mỗi clip đều **bắt đầu và kết thúc cùng 1 tư thế neo** (2 tay đặt trên bàn, nhìn thẳng mỉm cười nhẹ) để chuyển cảnh không bị giật!

## 2. Góc quay & bố cục (cực quan trọng!)
- Đặt điện thoại/camera cố định trên **tripod**, ngang tầm mắt, **không rung lắc**.
- **Kích thước khuôn mặt:** Ngồi cách camera vừa phải (lấy từ thắt lưng/bàn trở lên) sao cho chiều ngang khuôn mặt chiếm **~25–30% chiều rộng khung hình** (~180–220 px ở 720p). Vừa khít vùng crop `256×256` của model 2D lip-sync, miệng sẽ cực sắc nét!
- **Vùng an toàn TikTok:** Chừa trống **25% phía dưới** khung hình (nơi TikTok hiển thị comment) và **15% phía trên** (nơi đặt chữ chạy marquee & đồng hồ Flash Sale).
- **Ánh sáng:** Dùng đèn ringlight/softbox chiếu **đều 2 bên mặt**, tránh bóng đổ gắt dưới mũi/cằm. Áp một chút filter mịn da nhẹ giúp che đường viền ghép quanh hàm rất tự nhiên.

## 3. Diễn xuất khi quay (tránh lỗi hình ảnh!)
- **Tuyệt đối KHÔNG đưa tay, sản phẩm hoặc điện thoại che qua vùng miệng/cằm.** Khi giơ sản phẩm hãy để sang bên trái/phải ngực hoặc thấp hơn cằm.
- **Góc xoay đầu:** Xoay nhẹ tự nhiên trong khoảng **±15–20°**, có thể cúi nhẹ nhìn sản phẩm/điện thoại như người live thật, tránh quay ngang 90°.
- **Nên nói chuyện bình thường khi quay** (đọc tự do nội dung bán hàng để cơ hàm và khẩu hình đa dạng cho `Ultralight-Digital-Human` học đủ âm vị), xen kẽ vài nhịp cười mỉm.
- **Không dùng tua ngược (ping-pong)** cho các cảnh có hành động một chiều (rút khăn giấy, xịt nước hoa, mở nắp) — thay vào đó hãy dùng tư thế neo ở đầu & cuối clip.

## 4. Thu âm để clone giọng (VieNeu-TTS)
- Gắn **mic cài áo** (hoặc quay trong phòng kín ít vang, tắt quạt/điều hòa to).
- Dành riêng **10–15 giây đầu tiên** nói một đoạn rõ ràng, đúng tone bán hàng năng lượng (hơi hào hứng, rõ dấu thanh, không tiếng ồn nền) → sau đó bấm **Tách giọng 6s** ngay trong tab *Avatar & Giọng nói* của AILive Studio.
