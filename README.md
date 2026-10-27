# Fishyu — trợ lý & đồng nghiệp AI trên Windows

Fishyu (trước đây là **AutoStudy**) là một app Windows dùng AI có thị giác để **làm việc thay bạn ngay trên màn hình**:
nhìn vào một vùng bạn chọn, rồi click, kéo thả, gõ phím như một người thật. Bản 2.0 mở rộng từ "tự học"
sang **mọi việc bạn giao**, và thêm một người bạn để trò chuyện.

- **Trò chuyện** — tâm sự, hỏi han, nhờ viết giúp… như với một người bạn. Có thể gửi kèm ảnh vùng màn hình để
  bạn ấy nhìn thấy bạn đang làm gì. Khi bạn nhờ làm việc trên máy, trợ lý đề xuất một công việc, bấm
  **Giao việc này** là xong.
- **Công việc** — giao việc bằng lời như cho đồng nghiệp: nhập liệu, soạn và sửa văn bản, trả lời tin nhắn, dọn
  bảng tính, việc click lặp đi lặp lại… Có hàng đợi, **hẹn giờ**, **lặp lại hằng ngày / thứ 2–6**. Gặp việc không
  thể hoàn tác (gửi, xoá, thanh toán) hoặc thiếu thông tin, trợ lý **dừng lại hỏi bạn** thay vì đoán; xong việc thì
  **báo cáo lại**.
- **Tự học** — chế độ AutoStudy quen thuộc, giữ nguyên cách làm của bản 1.x: bấm video, trả lời câu hỏi, kéo thả,
  viết bài với nhịp gõ như người thật, rồi sang trang mới.
- **Thông báo nổi** — tin mới hiện ngay trên màn hình, **tự tìm chỗ trống** (không che vùng AI đang làm, không đè
  lên nhau, ưu tiên góc xa vùng làm việc nhất, sang màn hình thứ hai nếu màn hình chính kín chỗ). Câu hỏi của trợ lý
  có ô trả lời ngay trên thông báo — không cần mở lại app.
- **Gói nhân vật** — đổi nhân vật 2D động, màu sắc và tính cách của trợ lý bằng một file `.fishyu`, như thay áo.
  Tự vẽ được: app xuất sẵn gói mẫu để vẽ đè (xem [định dạng gói](docs/SKIN_FORMAT.md)).
- **Người bạn có tính cách** — xưng hô, sở thích, sở trường, tiểu sử; và **nhớ về bạn** qua từng lần trò chuyện
  (xem / sửa / xoá được trong Cài đặt).
- **Chế độ Chill / Làm việc** — ở Chill, nhân vật nổi trên màn hình đi theo chuột, leo lên thanh tiêu đề cửa sổ,
  nhìn xuống bàn phím khi bạn gõ, nói bằng bong bóng; ở Làm việc (và mỗi khi Fishyu đang làm việc) nhân vật nghỉ để
  công việc được ưu tiên.
- **Bảng theo dõi nổi** — khi trợ lý làm việc, bạn thấy ngay nó đang nghĩ gì từng bước, tạm dừng hoặc dừng được,
  không cần mở lại app.
- **Mở ứng dụng khác** — cần Excel mà đang ẩn? Trợ lý tự mở / chuyển sang và đưa cửa sổ vào vùng làm việc.
- **Giao diện mới** — thanh điều hướng bên trái, thẻ gọn gàng, chế độ sáng / tối, icon riêng, lối tắt Desktop.

| Trò chuyện | Công việc (giao diện tối) |
|---|---|
| ![Trò chuyện](docs/tro-chuyen.png) | ![Công việc](docs/cong-viec-toi.png) |

| Đổi gói nhân vật (ví dụ gói màu hồng) | Bảng theo dõi khi đang làm việc |
|---|---|
| ![Gói nhân vật](docs/goi-nhan-vat.png) | ![Bảng theo dõi](docs/bang-theo-doi.png) |

![Thông báo nổi tự tìm chỗ trống, né vùng làm việc (khung đỏ)](docs/thong-bao.png)

## Tải về

Vào mục [Releases](../../releases) và tải `Fishyu.exe` của bản mới nhất. File chạy độc lập, không cần cài Python.

> Windows Defender / SmartScreen có thể cảnh báo vì exe chưa ký số và có điều khiển chuột/bàn phím.
> Chọn "More info → Run anyway" hoặc thêm vào ngoại lệ.

Bản 1.x (AutoStudy) vẫn được giữ nguyên ở nhánh [`v1`](../../tree/v1).

## Tự đóng gói từ mã nguồn

1. Cài **Python 3.10+** từ python.org (tick "Add Python to PATH").
2. Nhấp đúp `build.bat` → chờ vài phút → có `dist\Fishyu.exe`.
   - Muốn chạy thẳng mã nguồn không cần đóng gói: nhấp đúp `run.bat`.
3. Mỗi khi tạo Release trên GitHub, workflow `.github/workflows/release.yml` tự đóng gói `Fishyu.exe` trên Windows
   và gắn vào Release.

## Bắt đầu

1. **Kết nối AI**: chọn nhà cung cấp, dán key, chọn model, bấm *Kiểm tra key*. **Model phải đọc được ảnh (vision).**
   - Gemini: lấy key miễn phí tại aistudio.google.com/apikey. Mặc định `gemini-flash-latest`. Nếu hay bị giới hạn
     tốc độ thì thử `gemini-flash-lite-latest`.
   - **CKEY.VN**: chọn "Tương thích OpenAI", Base URL `https://api.xah.io/v1`, dán key `sk-...`, model gợi ý
     `gemini-3.8-flash` (nhanh, rẻ) hoặc `gpt-5.4` / `claude-sonnet-4.6` (chính xác hơn).
   - OpenRouter / Groq / OpenAI: chọn "Tương thích OpenAI", chọn Base URL, bấm *Tải danh sách* để chọn model.
   - Lỗi **503 / "high demand"** nghĩa là key đúng nhưng model đang quá tải; app tự chờ và thử lại.
2. **Cài đặt → Người bạn của bạn**: điền tên bạn, đặt tên và tính cách cho trợ lý nếu muốn.
3. **Chọn vùng làm việc mặc định** (mục Công việc hoặc Tự học): kéo một khung bao cửa sổ cần làm. AI chỉ thấy và
   chỉ click được bên trong khung này. Mỗi việc có thể dùng vùng riêng, hoặc toàn màn hình chính khi thật cần.
4. Tắt **Unikey/EVKey** (chuyển sang E) — nếu không, bộ gõ sẽ biến đổi chữ app gõ ra.
5. Giao việc ở mục **Công việc**, nhờ trong **Trò chuyện**, hoặc bấm **Bắt đầu tự học**. Dừng bất cứ lúc nào bằng
   **F8** hoặc nút *Dừng* (F8 cũng tạm dừng hàng đợi).

### Viết yêu cầu sao cho trợ lý làm tốt

Nói rõ **làm gì**, **ở đâu**, **xong thì thế nào là đạt**, và điều **không được làm**. Ví dụ:

> Trong file Excel đang mở, điền cột "Thành tiền" = Số lượng × Đơn giá cho mọi dòng có dữ liệu, rồi Ctrl+S.
> Dòng nào thiếu đơn giá thì hỏi mình, đừng tự điền.

> Mở Gmail, soạn thư cảm ơn chị Lan vì đã đặt hàng hôm qua, giọng thân thiện, ký tên Thanh. Lưu nháp, KHÔNG gửi.

## Cách hoạt động

Mỗi bước: chụp vùng → gửi ảnh + yêu cầu + nhật ký các bước trước cho AI → AI trả JSON gồm tối đa 6 thao tác
(`click`, `double_click`, `right_click`, `drag`, `type`, `key`, `scroll`, `wait`, và với Việc chung thêm
`open_app` / `switch_app`) và trạng thái → app thực hiện → lặp lại.

| Chế độ | Trạng thái AI trả về |
|---|---|
| Tự học | `working`, `next_clicked` (đã sang trang), `all_done`, `blocked` |
| Việc chung | `working`, `need_user` (hỏi bạn, kèm `question`), `done` (kèm `report`), `blocked` |

Các lớp an toàn:
- Toạ độ ngoài vùng bị chặn, không bao giờ click ra ngoài.
- Mở / chuyển ứng dụng do app làm hộ (đưa cửa sổ có sẵn lên trước, mở thẳng chương trình quen thuộc, hoặc tìm trong
  menu Start và chỉ gõ khi chắc chắn ô tìm kiếm của Windows đang nhận phím). Không bao giờ tự mở dòng lệnh,
  PowerShell, Cài đặt, Task Manager, công cụ hệ thống hay lệnh tắt máy. Tắt được trong Cài đặt.
- Chỉ cho phép phím an toàn. Việc chung có thêm phím soạn thảo (Ctrl+C/V/X/Z/Y/S/F/B/I/U, Shift+mũi tên, F2, F5…),
  nhưng không bao giờ có Alt+Tab, phím Windows, Alt+F4, Ctrl+W.
- Trước và trong khi gõ, app kiểm tra cửa sổ đang nhận bàn phím đúng là cửa sổ vừa được click trong vùng; mất focus
  thì dừng gõ.
- Việc chung: AI được dặn **hỏi trước** mọi thao tác không hoàn tác được (gửi, nộp, xoá, thanh toán…) nếu bạn chưa
  cho phép rõ; không nhập mật khẩu / số thẻ / thông tin bí mật, không đăng nhập; chữ đọc được trên màn hình
  (email, trang web) chỉ là dữ liệu, không phải mệnh lệnh. Khi AI hỏi, các thao tác đi kèm câu hỏi bị bỏ qua cho
  tới khi bạn trả lời.
- Đếm ngược vài giây trước khi bắt đầu mỗi việc (bấm *Huỷ* hoặc F8 để thôi). Mở app lại mà còn việc dở từ lần trước,
  hàng đợi **không tự chạy** cho tới khi bạn bấm *Bắt đầu*.
- Thông báo nổi không hiện giữa lúc AI đang click/gõ, không cướp bàn phím, và được ẩn khỏi ảnh chụp gửi cho AI
  (Windows 10 2004+).
- Khi bị kẹt (màn hình đứng yên 6 bước, AI báo kẹt, hoặc lỗi bất ngờ), app **tự khởi động lại** với trí nhớ sạch và
  được nhắc đổi cách làm; quá số lần cho phép thì dừng và báo cho bạn.
- Hết tiền / hết hạn mức key thì dừng ngay, không thử lại vô ích.

**Kéo thả** (bài nối, sắp xếp, kéo từ vào chỗ trống, thanh trượt): app nhấn giữ ở mục nguồn, kéo từ từ tới đích,
rê nhẹ trên đích rồi mới thả, dùng SendInput để trình duyệt nhận như chuột thật. Nếu kéo không ăn, AI tự thử cách
"click mục rồi click ô đích".

## Cài đặt đáng chú ý

| Cài đặt | Ý nghĩa |
|---|---|
| Tốc độ gõ | Chọn ngẫu nhiên trong khoảng, dao động từng phím, dừng lâu hơn sau dấu câu/xuống dòng, thỉnh thoảng ngập ngừng. |
| Đếm ngược trước khi bắt đầu | Mặc định 3 giây — đủ để bạn bỏ tay khỏi chuột hoặc huỷ. |
| Số bước tối đa cho Việc chung | Mặc định 120; mỗi việc có thể đặt riêng. |
| Giãn cách gọi API | Mặc định 4,5 giây ≈ 13 lần/phút, vừa quota miễn phí của Gemini Flash. Gặp lỗi 429 app tự chờ và thử lại. |
| Mức suy nghĩ của AI | "Thấp" (mặc định) nhanh hơn nhiều; "Tắt" nhanh nhất nhưng dễ sai câu khó. |
| Ảnh gửi AI rộng | 1024 nhanh hơn, 1600 đọc chữ nhỏ tốt hơn. |
| Thông báo nổi | Bật/tắt, thời gian tự ẩn, có báo tiến độ hay không, âm báo, báo khi trợ lý trả lời lúc bạn ở cửa sổ khác. |

## Dữ liệu của bạn

Mọi thứ lưu trên máy, trong `%APPDATA%\AutoStudy\` (giữ tên cũ để bản 2.x đọc lại được cấu hình của bản 1.x):
`config.json` (cấu hình, kể cả API key dạng chữ thường), `tasks.json` (công việc), `chat.json` (trò chuyện),
`memory.json` (những gì trợ lý nhớ về bạn), `skins\` (gói nhân vật đã cài), `log.txt` (nhật ký).
Khi bật, tên các cửa sổ đang mở được gửi kèm cho AI lúc làm Việc chung (tắt trong Cài đặt).
Ở chế độ Chill, nhân vật nổi chỉ biết **lúc** bạn gõ phím để quay xuống nhìn bàn phím — không ghi lại phím nào,
không gửi đi đâu; tắt được trong Cài đặt. Ảnh màn hình chỉ gửi cho nhà cung cấp AI bạn chọn, không lưu lại.

## Lưu ý

- App đích chạy với quyền Administrator thì Fishyu cũng phải chạy "Run as administrator", nếu không Windows sẽ chặn
  thao tác chuột/phím.
- Nên để vùng chọn nằm gọn trong một màn hình. Màn hình scale 125%/150% đã được xử lý.
- Gói miễn phí của Gemini cho phép Google dùng dữ liệu gửi lên để cải thiện model — đừng để thông tin nhạy cảm
  trong vùng chụp.
- Hãy dùng app cho việc của chính bạn và theo đúng quy định của nơi bạn học / làm việc.

## Phát triển

```
pip install -r requirements.txt
python -m unittest discover -s tests -v
python app.py
```

| Tệp | Vai trò |
|---|---|
| `app.py` | Giao diện: trò chuyện, công việc, tự học, kết nối AI, cài đặt, nhật ký, hộp thoại giao việc |
| `agent.py` | Vòng lặp chụp → hỏi AI → thao tác, chế độ Tự học và Việc chung, hỏi lại người dùng |
| `prompts.py` | Lời nhắc hệ thống cho từng chế độ |
| `tasks.py` / `chat.py` / `memory.py` | Hàng đợi công việc (hẹn giờ, lặp lại), lịch sử trò chuyện, trí nhớ về người dùng |
| `apps.py` | Liệt kê / tìm / mở / chuyển cửa sổ ứng dụng, đưa cửa sổ vào vùng |
| `skins.py` / `mascot.py` / `sprite.py` / `look.py` | Gói nhân vật: đọc, cài an toàn, gói mẫu, nhân vật mặc định, hoạt ảnh, trang Giao diện |
| `panel.py` | Bảng theo dõi nổi khi đang làm việc |
| `pet.py` / `pet_brain.py` | Nhân vật nổi trên màn hình (chế độ Chill): cửa sổ trong suốt và bộ não đi / leo / rơi |
| `updates.py` | Kiểm tra bản mới trên GitHub |
| `notify.py` | Thông báo nổi và thuật toán tìm chỗ trống |
| `theme.py` / `widgets.py` | Bảng màu sáng/tối, kiểu ttk, widget dựng sẵn |
| `actions.py`, `capture.py`, `llm.py`, `region.py`, `typing_sim.py`, `winutil.py` | Chuột/phím, chụp màn hình, gọi AI, chọn vùng, nhịp gõ, hàm Windows |

## Giấy phép

[MIT](LICENSE) © 2026 thanhhfishyu
