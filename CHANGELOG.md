# Nhật ký thay đổi

## 2.2.1
- Gói nhân vật: mỗi trạng thái khai báo được hướng riêng (`"facing": "front"` cho tư thế nhìn thẳng — nhân vật nổi
  không lật những tư thế này khi đi sang phía kia, giữ đúng tay cầm đồ và màu mắt hai bên).

## 2.2.0

### Mới
- **Hai chế độ: Chill và Làm việc** (chọn ở thanh bên).
  - **Chill**: nhân vật nổi trên màn hình chơi cùng bạn — đi theo chuột, chuột ở trên cao thì bám cạnh cửa sổ leo
    lên thanh tiêu đề (cạnh hơi cao thì nhảy lên bám), chuột ở thấp thì bước khỏi mép rơi xuống, bạn gõ phím thì
    đứng lại nhìn xuống bàn phím, rảnh thì ngồi rồi ngủ gật. Kéo để nhấc lên và thả, nhấp đúp để trò chuyện, chuột
    phải để mở menu. Trợ lý trả lời lúc bạn ở cửa sổ khác thì nhân vật nói bằng bong bóng.
  - **Làm việc**: ẩn nhân vật, ưu tiên công việc. Khi Fishyu bắt đầu một việc, nhân vật tự nghỉ để không vướng chuột;
    xong việc thì quay lại và báo kết quả.
  - Tự ẩn khi bạn xem phim / chơi game toàn màn hình. Chỉ biết lúc bạn gõ phím, không ghi lại phím nào.
- Gói nhân vật thêm 6 trạng thái tuỳ chọn cho nhân vật nổi: `walk`, `climb`, `fall`, `drag`, `type`, `sit`
  (thiếu thì dùng trạng thái gần giống), và khoá `character.facing` để chỉ cần vẽ một hướng.
- Gói mẫu có thêm `khung_can_chinh.png` (lớp căn chỉnh 512×512) và `tong_quan_trang_thai.png`.

## 2.1.0

### Sửa lỗi
- **Trợ lý mở được ứng dụng khác.** Thêm thao tác `open_app` / `switch_app`: mở Excel, Word, Zalo… (kể cả
  cửa sổ đang thu nhỏ hay bị ẩn), tự đưa cửa sổ vào khớp vùng làm việc để AI nhìn thấy. App mở hộ theo cách an
  toàn (đưa cửa sổ có sẵn lên trước → mở thẳng chương trình quen thuộc → tìm trong menu Start), và từ chối các
  công cụ hệ thống (cmd, PowerShell, Cài đặt, Task Manager, tắt máy…). AI được biết tên các cửa sổ đang mở.
- **Xem được trợ lý nghĩ gì khi đang chạy việc**: bảng theo dõi nổi hiện nhân vật, việc đang làm, suy nghĩ của AI
  từng bước, nhật ký trực tiếp, nút Tạm dừng / Tiếp tục / Dừng. Bảng tự né vùng làm việc, kéo đi đâu cũng được.
- **Có icon riêng**: exe có icon, cửa sổ và taskbar dùng icon của nhân vật, nút tạo biểu tượng ngoài Desktop
  và Start Menu (lần đầu chạy bản exe app tự gợi ý).

### Mới
- **Gói nhân vật `.fishyu`** (trang *Giao diện*): đổi nhân vật 2D động, màu giao diện và tính cách bằng cách chọn
  gói. Nhận thư mục khung PNG, spritesheet hoặc GIF/WebP; nút tạo gói mẫu để vẽ đè và đóng gói để chia sẻ.
  Định dạng: [docs/SKIN_FORMAT.md](docs/SKIN_FORMAT.md). Nhân vật mặc định mới: chú cá Fishyu với 9 trạng thái.
- Nhân vật xuất hiện cạnh khung chat, trên bảng theo dõi và thông báo; biểu lộ cảm xúc theo câu trả lời
  (vui, buồn, suy nghĩ, chào, ngủ gật khi rảnh lâu…).
- **Hồ sơ nhân vật chi tiết**: xưng hô, tính cách, sở thích, sở trường, tiểu sử.
- **Trí nhớ về bạn**: trợ lý tự ghi nhớ sở thích, thói quen, tính cách của bạn qua trò chuyện (lọc bỏ thông tin
  trông như bí mật), dùng cả khi làm việc. Xem, sửa, xoá trong *Cài đặt → Về bạn*; tắt được.
- Tự kiểm tra bản mới trên GitHub mỗi ngày (tắt được).

### Thay đổi
- Cửa sổ app và thông báo chỉ bị ẩn khỏi ảnh chụp màn hình trong lúc AI đang làm việc (bạn chụp màn hình app
  bình thường lúc khác).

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
