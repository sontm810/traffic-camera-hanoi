# 🚦 Camera Giao Thông Hà Nội — Web App + Cảnh báo GPS

Prototype: xem 12 camera Hà Nội **trực tiếp** trên web + tự động cảnh báo
ùn tắc gửi tin nhắn khi điện thoại (GPS) tiến vào vùng camera.

## Chạy
    cd ~/traffic-hanoi
    ~/ai-project/.venv/bin/python server.py
    → Mở trình duyệt: http://localhost:8090

## Tính năng
- **Bản đồ**: 12 camera đánh dấu trên OpenStreetMap, bấm marker → cuộn tới camera
- **Live stream thời gian thực** (MJPEG ~8fps) cho từng camera
- **Vị trí ghi rõ phía dưới mỗi camera**: tên + địa chỉ + tọa độ
- **Trạng thái ùn tắc** tự cập nhật mỗi 20 giây (badge xanh/vàng/đỏ)
- **Cảnh báo GPS**: POST /api/check {lat,lng} → tìm camera gần nhất (≤1500m)
  → phân tích 2 khung hình → nếu ÙN TẮC → gửi Telegram (nếu có token)

## Cách hoạt động (phân tích ùn tắc — OpenCV, không cần train)
- `density`: % pixel "xe cộ" trong vùng mặt đường (ROI) — nhiều xe = ùn
- `motion`: % pixel thay đổi giữa 2 khung hình — xe đang chạy hay đứng yên
- `score = density*0.6 + motion*0.4` → <25 Thoáng · 25-50 Bình thường · >50 ÙN TẮC

## Cấu hình camera — cameras.json
Mỗi camera: id, name, address (hiện dưới màn hình), lat/lng, source, roi.
- `source: "demo:free"|"demo:jam"` → cảnh giả lập (hiện tại)
- `source: "url"` + `"url": "https://...jpg"` → ảnh thật từ iHanoi/Sở GTVT
- `roi: [x1,y1,x2,y2]` → vùng mặt đường để phân tích (bắt buộc với ảnh thật)

## Telegram
    export TELEGRAM_BOT_TOKEN="..." TELEGRAM_CHAT_ID="5604052307"
    (chưa có token → cảnh báo in ra console)

## Nối GPS điện thoại thật (bước tiếp theo)
- Android: Termux `termux-location -p network` → POST /api/check mỗi 30s
- Hoặc app Android nhỏ (như cafemanager) gửi GPS lên server
- Hoặc Tasker: cấu hình HTTP Post khi vị trí thay đổi

## Việc cần làm khi có nguồn thật
1. Lấy danh sách camera thật (iHanoi) kèm tọa độ chính xác
2. Đổi source thành URL ảnh + vẽ ROI cho từng camera
3. Tinh chỉnh ngưỡng theo ảnh thật
