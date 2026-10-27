# Nhật ký thay đổi

## 2.0.0 — 27/10/2026

Đổi tên hiển thị từ **AutoStudy** thành **Fishyu**: từ một app tự học thành trợ lý kiêm đồng nghiệp làm việc thay bạn.

### Mới
- **Giao việc ngoài giáo dục** (chế độ *Việc chung*): mô tả việc bằng lời, trợ lý tự làm trong vùng màn hình đã chọn,
  hỏi lại khi thiếu thông tin hoặc trước thao tác không thể hoàn tác, và báo cáo kết quả khi xong.
- **Hàng đợi công việc** với hẹn giờ, lặp lại hằng ngày / thứ 2–6, đổi thứ tự, làm lại, lịch sử kết quả.
- **Trò chuyện** với trợ lý như một người bạn: nhớ lịch sử, có thể nhìn ảnh vùng màn hình, tự đề xuất công việc ngay
  trong cuộc trò chuyện. Tuỳ chỉnh tên bạn, tên và tính cách trợ lý.
- **Thông báo nổi** tự tìm chỗ trống trên màn hình (không che vùng làm việc, không chồng lên nhau, hỗ trợ nhiều màn
  hình), không cướp bàn phím, ẩn khỏi ảnh chụp gửi AI; trả lời câu hỏi của trợ lý ngay trên thông báo.
- Mỗi việc có thể dùng vùng mặc định, vùng riêng, hoặc toàn màn hình chính.
- Đếm ngược trước khi bắt đầu mỗi việc; F8 dừng việc đang làm và tạm dừng hàng đợi.
- Giấy phép **MIT**.
- Bộ kiểm tra tự động (`tests/`) và GitHub Actions: kiểm tra trên Windows cho mỗi lần đẩy code, tự đóng gói
  `Fishyu.exe` gắn vào Release.

### Thay đổi
- Giao diện mới: thanh điều hướng bên trái, thẻ, ô tick/nút chọn vẽ lại sắc nét theo DPI, chế độ sáng/tối, cài đặt tự lưu.
- Kiểm tra cửa sổ nhận bàn phím theo chỗ vừa click (đúng hơn khi vùng chứa nhiều cửa sổ), kiểm tra dày hơn trong lúc gõ.
- File exe đổi tên thành `Fishyu.exe`.

### Giữ nguyên
- Chế độ Tự học dùng đúng lời nhắc và cách làm của 1.x (video, câu hỏi, kéo thả, viết bài, sang trang, tự khởi động lại).
- Cấu hình, API key và vùng đã chọn của 1.x được đọc lại tự động (`%APPDATA%\AutoStudy\`).

## 1.0.0

Bản AutoStudy đầu tiên: app Windows tự học bằng AI có thị giác.
