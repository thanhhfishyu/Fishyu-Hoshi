# AutoStudy — tự học tự động cho app học cá nhân

App Windows dùng AI có thị giác để làm bài trong **đúng một vùng màn hình** bạn chọn:
bấm play video, trả lời câu hỏi, gõ bài viết với nhịp gõ như người thật, rồi bấm sang trang mới.

## Cài và đóng gói

1. Cài **Python 3.10+** từ python.org (tick "Add Python to PATH").
2. Nhấp đúp `build.bat` → chờ vài phút → có `dist\AutoStudy.exe`. File .exe này chạy độc lập, có thể copy đi máy khác.
   - Muốn chạy thẳng mã nguồn không cần đóng gói: nhấp đúp `run.bat`.
   - Windows Defender / SmartScreen có thể cảnh báo vì exe tự build chưa ký số và có điều khiển chuột/bàn phím. Chọn "More info → Run anyway" hoặc thêm vào ngoại lệ.

## Dùng

1. **API**: chọn nhà cung cấp, dán key, chọn model, bấm *Kiểm tra key*.
   - Gemini: lấy key miễn phí tại aistudio.google.com/apikey. Mặc định `gemini-flash-latest` (luôn trỏ tới bản Flash mới nhất). Nếu hay bị giới hạn tốc độ thì thử `gemini-flash-lite-latest`.
   - **CKEY.VN**: chọn "Tương thích OpenAI", Base URL `https://api.xah.io/v1`, dán key `sk-...`, model gợi ý `gemini-3.8-flash` (nhanh, rẻ) hoặc `gpt-5.4` / `claude-sonnet-4.6` (chính xác hơn). Nên dùng model không có tiền tố `ten-nguoi-ban/`.
   - Lỗi **503 / "high demand"** nghĩa là key đúng nhưng model đang quá tải phía nhà cung cấp; app tự chờ và thử lại.
   - OpenRouter / Groq / OpenAI: chọn "Tương thích OpenAI", chọn Base URL, bấm *Tải danh sách* để chọn model. **Model phải đọc được ảnh (vision).**
2. **Chọn vùng**: bấm *Chọn vùng*, kéo một khung bao phần nội dung bài học. AI chỉ thấy và chỉ click được bên trong khung này.
3. Tắt **Unikey/EVKey** (chuyển sang E) — nếu không, bộ gõ sẽ biến đổi chữ app gõ ra.
4. Bấm **Bắt đầu**. Dừng bất cứ lúc nào bằng **F8** hoặc nút Dừng.

Nhật ký chạy được lưu ở `%APPDATA%\AutoStudy\log.txt`, cấu hình (kể cả API key, dạng chữ thường) ở `%APPDATA%\AutoStudy\config.json`.

## Cách hoạt động

Mỗi bước: chụp vùng → gửi ảnh + nhật ký các bước trước cho AI → AI trả JSON gồm tối đa 5 thao tác
(`click`, `double_click`, `drag`, `type`, `key`, `scroll`, `wait`) và trạng thái trang (`working`, `next_clicked`, `all_done`, `blocked`) → app thực hiện → lặp lại.

Các lớp an toàn:
- Toạ độ ngoài vùng bị chặn, không bao giờ click ra ngoài.
- Chỉ cho phép phím an toàn (không có Alt+Tab, phím Windows, Alt+F4…).
- Trước khi gõ, app kiểm tra cửa sổ đang nhận bàn phím đúng là cửa sổ trong vùng; nếu mất focus giữa chừng thì dừng gõ.
- Khi bị kẹt (màn hình đứng yên 6 bước, AI báo kẹt 3 lần, hoặc lỗi bất ngờ), app **tự khởi động lại**: xoá trí nhớ, nhìn lại màn hình từ đầu và được nhắc đổi cách làm. Tối đa N lần mỗi trang (mặc định 3), quá thì mới dừng hẳn.
- Hết tiền / hết hạn mức key thì dừng ngay, không thử lại vô ích.
- Tự dừng khi: AI báo xong hoặc chạm giới hạn số trang/số bước.

**Kiểm tra hạn mức**: nút này thử đọc hạn mức qua API kiểu OpenAI (`/dashboard/billing/...`). Nhiều proxy bán key hỗ trợ; nếu nhà cung cấp không hỗ trợ thì phải xem trong trang tài khoản của người tạo key. Cuối mỗi lần chạy, log ghi tổng số lần gọi và số token đã dùng.

**Kéo thả** (bài nối, sắp xếp thứ tự, kéo từ vào chỗ trống, phân loại, thanh trượt): app nhấn giữ ở mục nguồn,
kéo từ từ tới đích, rê nhẹ trên đích rồi mới thả, dùng SendInput để trình duyệt nhận như chuột thật.
Nếu kéo không ăn, AI tự thử cách "click mục rồi click ô đích". Cả điểm đầu và điểm cuối đều phải nằm trong vùng.

## Cài đặt đáng chú ý

| Cài đặt | Ý nghĩa |
|---|---|
| Tốc độ gõ | Chọn ngẫu nhiên trong khoảng, dao động từng phím, dừng lâu hơn sau dấu câu/xuống dòng, thỉnh thoảng ngập ngừng giữa các từ. |
| Giãn cách gọi API | Mặc định 4,5 giây ≈ 13 lần/phút, vừa quota free của Gemini Flash. Gặp lỗi 429 app tự chờ và thử lại. |
| Mức suy nghĩ của AI | "Thấp" (mặc định) nhanh hơn nhiều so với để model tự suy nghĩ; "Tắt" nhanh nhất nhưng dễ sai câu khó. App tự bỏ tham số này nếu model/proxy không hỗ trợ. |
| Ảnh gửi AI rộng | 1024 nhanh hơn, 1600 đọc chữ nhỏ tốt hơn. |
| Chế độ nhanh | Rút ngắn thời gian chờ giữa các thao tác và chuyển trang. Log hiện "AI x.xs" là thời gian model trả lời mỗi bước. |
| Vẽ lưới toạ độ | Bật khi dùng model nhỏ hay click lệch. |
| Ghi chú thêm cho AI | Ví dụ: `Nút sang bài mới tên là "Bài tiếp theo" ở góc dưới phải`. |

## Lưu ý

- App học chạy với quyền Administrator thì app này cũng phải chạy "Run as administrator", nếu không Windows sẽ chặn thao tác chuột/phím.
- Nên dùng một màn hình, để vùng chọn nằm gọn trong một màn hình. Màn hình scale 125%/150% đã được xử lý.
- Gói miễn phí của Gemini cho phép Google dùng dữ liệu gửi lên để cải thiện model — đừng để thông tin nhạy cảm trong vùng chụp.
