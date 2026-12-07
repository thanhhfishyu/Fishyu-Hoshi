# Nhật ký thay đổi

## 3.3.0 — Việc trên web luôn làm ngầm

### Sửa lỗi
- **Giao việc trên web mà trợ lý vẫn dùng chuột trên màn hình của bạn**: trình duyệt ngầm chỉ chạy khi việc được để
  đúng chế độ "Trình duyệt ngầm", trong khi việc tạo mới mặc định là "Việc chung", trò chuyện đôi khi đề xuất "Việc
  chung", còn nút **Tự học** luôn làm trên màn hình. Giờ app tự nhận ra việc trên web và chạy trong trình duyệt riêng:
  - việc có địa chỉ trang (azota.vn/…, https://…), hoặc nhắc tới YouTube, Gmail, Google Form / Docs / Drive /
    Classroom, Facebook, Shopee, Azota, Quizizz, OLM…, hoặc "trang web", "online", "tra cứu"…;
  - việc nhắc tới app trên máy (Excel, Word, Zalo, Premiere, thư mục…) vẫn giữ cách làm cũ;
  - **Tự học**: nếu vùng tự học đang là một trang trong Chrome / Edge / Cốc Cốc… của bạn, app đọc địa chỉ trang đó và
    làm ngầm cùng trang trong trình duyệt riêng (lần đầu có thể cần đăng nhập lại ở trình duyệt của trợ lý).
  - Mỗi lần chuyển đều có thông báo; tắt ở Cài đặt → Trình duyệt của trợ lý.

### Mới
- Trình duyệt ngầm: trợ lý bấm được theo **chữ hiện trên nút / link** (`{"type": "click", "text": "Nộp bài"}`) khi
  phần tử không có trong danh sách — chính xác hơn đoán toạ độ trên ảnh.

## 3.2.0 — Cá voi Fishyu

### Mới
- **Nhân vật Fishyu giờ là cá voi nhỏ kiểu pixel**: đủ 22 trạng thái như cũ. Lúc rảnh thỉnh thoảng
  cá voi vươn mình rồi phun nước từ lỗ thở trên đầu; cũng phun khi vui / chào / cổ vũ.
- **Tiếp đất bắn nước** (chế độ Chill): nhân vật nổi rơi mạnh xuống mặt đất / thanh tiêu đề cửa sổ (bị thả từ trên
  cao, rơi khỏi cửa sổ) thì bẹp người, nước bắn tung hai bên thành vũng rồi nhỏ dần. Bước hụt một chút hay leo lên
  tới mép cửa sổ thì không bắn. Gói nhân vật tự vẽ có thể thêm trạng thái `land`; thiếu thì đứng yên như cũ.
  Icon app và gói mẫu (Giao diện → Tự vẽ nhân vật) dùng hình mới.
- Giao diện đổi sang tông xanh biển (sáng và tối) cho hợp với nhân vật; chữ phụ đậm hơn, dễ đọc hơn.
- Cài đặt → Khi làm việc: các tuỳ chọn bấm chính xác & tự gỡ kẹt gom vào mục **Nâng cao** thu gọn.

### Sửa lỗi
- Trang Giao diện: bấm chọn Sáng / Tối báo lỗi và không đổi được (trùng tên với nút chế độ Chill / Làm việc).
- Nút "Xem trò chuyện cũ" trong nhật ký ký ức tự tạo thư mục nếu chưa có thay vì không làm gì.

### Bên trong
- `agent.py`: bốn chế độ dùng chung một khung bước (gọi AI, đọc trạng thái, hỏi bạn, kết thúc) thay vì mỗi chế độ
  tự chép lại; lời nhắn gửi AI giữ nguyên từng chữ.
- `app.py` tách các trang Trò chuyện, Công việc, Kết nối AI, Cài đặt sang `chat_ui.py`, `tasks_ui.py`, `api_ui.py`,
  `settings_ui.py`. Giới hạn các ô số chỉ khai báo một lần ở `config.LIMITS`.
- Cách đóng gói exe nằm trong `FishyuHoshi.spec`, dùng chung cho `build.bat`, CI và Release.

## 3.1.1

### Sửa lỗi
- **"Không mở được trình duyệt của trợ lý — Target page, context or browser has been closed"**: sau khi cửa sổ
  trình duyệt của trợ lý bị đóng (bấm ✕ sau khi đăng nhập, hoặc trình duyệt bị tắt / lỗi), app vẫn tưởng nó còn mở nên
  lần bấm nào sau đó cũng báo lỗi này cho tới khi tắt app. Giờ app nhận ra trình duyệt đã đóng và tự mở lại (đăng nhập
  vẫn còn vì được lưu trong hồ sơ). Đang làm việc dở mà trình duyệt bị đóng thì trợ lý mở lại và quay về trang cũ,
  không dừng cả việc.
- Không mở được Edge / Chrome thì nhật ký ghi đủ chi tiết lỗi để dễ tìm nguyên nhân.

## 3.1.0 — Làm ngầm trên trình duyệt

### Mới
- **Chế độ "Trình duyệt ngầm"** cho việc trên web: trợ lý làm trong một trình duyệt riêng (Edge có sẵn trên Windows,
  hoặc Chrome) nằm ngoài màn hình, **không dùng chuột / bàn phím thật** — bạn vẫn dùng máy bình thường (edit video,
  chơi game…), nhân vật nổi vẫn ở lại chơi.
  - Trợ lý thấy ảnh chụp thẳng từ trang (không bị cửa sổ khác che) và danh sách nút / ô nhập / mục chọn / mục kéo thả
    trên trang (kể cả trong iframe), có số id vẽ lên ảnh; thao tác theo id: bấm, gõ (điền đúng từng chữ tiếng Việt,
    không qua bộ gõ), chọn trong danh sách, kéo thả, cuộn, phím, mở địa chỉ, quay lại, chuyển tab; tab mới mở ra thì tự
    làm ở đó; `read_page` đọc chữ cả trang.
  - Kéo thả vào ô nhỏ: tự thử thả quanh đích và nhớ chỗ lệch theo trang (như 3.0).
  - Nghe: trình duyệt của trợ lý tắt tiếng với bạn; app thu tiếng ngay trong trang (thẻ audio / video, Web Audio) rồi
    chép lời; file âm thanh ở tên miền khác (trình duyệt chặn thu) thì tải thẳng file về chép lời.
  - Đăng nhập, captcha, mã xác minh: trợ lý hỏi bạn và cửa sổ trình duyệt tự hiện giữa màn hình; trả lời xong là lui
    về ngầm. Không bao giờ gõ vào ô mật khẩu; chặn các phím đóng cửa sổ / công cụ nhà phát triển.
  - Trình duyệt chạy ngầm không bị "làm chậm khi nằm nền" (video, đồng hồ đếm giờ trên trang chạy bình thường).
- Giao việc: chế độ **Trình duyệt ngầm** + ô **Trang web** (địa chỉ bắt đầu) + nút mở trình duyệt để đăng nhập trước.
  Trò chuyện: trợ lý tự đề xuất chế độ này cho việc trên web.
- Bảng theo dõi: ảnh trang trợ lý đang làm (cập nhật mỗi bước), nút **🌐 Xem / Ẩn** trình duyệt.
- Cài đặt → **Trình duyệt của trợ lý**: mở để đăng nhập / xem, ẩn, đóng, mở thư mục dữ liệu; chọn Edge / Chrome; tắt
  tiếng; rảnh bao lâu thì tự đóng cho nhẹ máy (mặc định 20 phút).
- Xong việc ngầm: chỉ báo bằng thông báo nổi và tin nhắn trong trò chuyện, không bật cửa sổ app lên che việc bạn đang
  làm.

### Lưu ý
- `FishyuHoshi.exe` nặng hơn (khoảng +40 MB) vì có thêm thư viện điều khiển trình duyệt (Playwright). Không tải thêm trình
  duyệt nào — dùng Edge / Chrome đã có trên máy.
- Hồ sơ trình duyệt của trợ lý nằm ở `%APPDATA%\AutoStudy\browser` — tách biệt với trình duyệt của bạn.

## 3.0.0 — Fishyu Hoshi

### Đổi tên
- Fishyu-ED → **Fishyu Hoshi**. File chạy giờ là `FishyuHoshi.exe`; icon thêm ngôi sao nhỏ (hoshi = ngôi sao).
- Dữ liệu vẫn ở `%APPDATA%\AutoStudy` — cài đặt, API key, trò chuyện, trí nhớ, nông trại… giữ nguyên.
- Lần đầu chạy bản mới: biểu tượng cũ "Fishyu" ngoài Desktop / Start Menu được thay bằng "Fishyu Hoshi" trỏ tới bản
  mới. Nhân vật trợ lý vẫn tên Fishyu (đổi được ở Cài đặt).

### Sửa lỗi: AI hay bấm sai chỗ
- **Cú bấm trúng cửa sổ của chính app**: bảng theo dõi, thông báo nổi, nhân vật được ẩn khỏi ảnh gửi AI nên AI
  "nhìn xuyên" qua chúng, nhưng chuột thì không — bấm vào chỗ bị che là trượt (hay gặp khi vùng làm việc là cả màn
  hình). Giờ lúc AI bấm / kéo / cuộn, các cửa sổ đó cho bấm xuyên qua rồi trở lại ngay. Kiểm tra "cửa sổ đang nhận
  bàn phím" trước khi gõ cũng bỏ qua chúng (trước đây có thể dừng gõ nhầm).
- **AI thấy mình bấm lệch**: ảnh bước sau có vòng đỏ đánh số đúng chỗ vừa bấm (kéo thả: "from" / "to"); lời nhắc
  dặn AI chỉnh theo độ lệch đó.
- **Đánh số nút / ô lên ảnh** (Việc chung, app đọc được UI Automation): số vàng khớp danh sách id, AI bấm theo số
  thay vì đoán toạ độ.
- Bấm theo toạ độ rơi sát mép (≤ 14 px) một nút / ô → tự bấm vào giữa nó.
- Model trả toạ độ theo pixel của ảnh (số > 1000 nằm trong cỡ ảnh) → tự nhận ra, đổi về thang 0–1000 cho cả phần còn
  lại của việc.
- Ảnh gửi đi ghi rõ kích thước và nhắc "thang 0–1000, x trước"; API kiểu OpenAI gửi ảnh ở chế độ chi tiết cao.
- Bản exe được kiểm tra trên Windows là "per-monitor DPI aware" (ảnh chụp và chuột cùng dùng pixel thật).

### Mới
- **Kéo thả vào ô nhỏ**: thả xong mà ô nguồn / ô đích không đổi → tự kéo lại và thả ở vài điểm quanh đích (lệch
  8–16 px, ưu tiên lên / xuống, tối đa 4 lần). Điểm lệch nào ăn được ghi nhớ theo chương trình — với trình duyệt
  theo tên trang (vd. "chrome.exe | azota") — trong `drag_tips.json`, lần sau thử chỗ đó trước. AI được báo đã thả lệch
  bao nhiêu; thử hết vẫn không ăn thì AI được gợi ý cách "bấm mục rồi bấm ô đích".
- **Kiểm tra AI bấm có chuẩn không** (Kết nối AI → Tốc độ & chất lượng): một khung có các hình tròn A–D.
  - Phần máy (không cần AI): ảnh chụp đúng chỗ chưa, chuột tới đúng pixel chưa — lệch thì báo do phóng to màn hình /
    nhiều màn hình.
  - Phần model: hỏi AI tâm 3 hình, đo lệch trung bình (px), số lần trúng, đánh dấu × chỗ AI chỉ. Phát hiện model viết
    toạ độ ngược [y, x] hoặc theo pixel → app tự đổi lại cho model đó từ giờ. Lệch nhiều thì gợi ý bật lưới, ảnh
    1600 px, vùng nhỏ hơn hoặc đổi model.
- Cài đặt → Khi làm việc: bật / tắt vòng đỏ chỗ vừa bấm, đánh số phần tử lên ảnh, thử lại khi thả trượt.

### Sửa lỗi: tính năng nghe hay báo "không nghe thấy gì"
- Nghe **mọi loa / tai nghe cùng lúc** rồi lấy thiết bị thật sự có tiếng — trước chỉ nghe thiết bị mặc định, trong
  khi trình duyệt / app có thể đang phát ra thiết bị khác (tai nghe Bluetooth, HDMI…).
- **Đang phát sẵn thì không bấm nút phát**: trước đây AI bấm vào nút ▶ của đoạn đang chạy → thành *tạm dừng* →
  không còn tiếng.
- Ngưỡng "có tiếng" thấp hơn nhiều (âm lượng nhỏ vẫn nhận); chờ 5 giây im lặng mới coi là hết (bài nghe hay ngừng 3–4
  giây giữa câu).
- Có tiếng nhưng bản chép lời trống → báo rõ cho AI (có thể chỉ có nhạc / model không nghe được âm thanh); proxy giả
  lập Whisper trả về rỗng thì hỏi thẳng model chat.
- Nhật ký ghi thiết bị đang nghe, thiết bị thu được tiếng và độ to lớn nhất để dễ tìm lỗi.

## 2.5.0

### Mới
- **Nghe âm thanh máy tính phát ra** cho việc cần nghe — bài nghe tiếng Anh, video bài giảng, tin nhắn thoại, chính
  tả… ở cả Việc chung và Tự học:
  - Trợ lý dùng thao tác mới `listen`: app bắt đầu ghi **trước**, rồi mới bấm nút phát (không hụt câu đầu), nghe tới
    khi âm thanh dừng vài giây hoặc hết thời gian tối đa, chuyển thành chữ rồi đưa bản chép lời cho trợ lý làm tiếp.
  - Chỉ ghi tiếng **loa / tai nghe** (WASAPI loopback của Windows) — **không bật micro**. Không cần cài thêm gì, không
    cần bật "Stereo Mix".
  - Bản chép lời giữ đúng ngôn ngữ đang nói (không dịch), tách lượt người nói, ghi chú tiếng động quan trọng.
  - Không nghe thấy gì sau 10 giây thì báo trợ lý (có thể chưa bấm phát, trình phát đang tắt tiếng…). Bấm Dừng (F8)
    là thôi nghe ngay.
  - Trong lúc nghe: giọng đọc của Fishyu tạm dừng, thông báo của app chờ nghe xong mới hiện, bảng theo dõi hiện
    "♪ Mình đang nghe…".
- **Nghe file ghi âm** ở chế độ Làm với file: `read_file` trên `.mp3`, `.wav`, `.ogg`, `.flac`, `.aac`… trả về bản
  chép lời — nhanh hơn phát thật, dùng cho biên bản họp, tóm tắt bài giảng, chép lời tin nhắn thoại.
- Cài đặt → Khi làm việc: bật / tắt cho trợ lý nghe, thời gian nghe tối đa mỗi lần.
- Nhà cung cấp kiểu OpenAI không có API Whisper (nhiều proxy bán lại Gemini): âm thanh được gửi thẳng vào model chat
  đang dùng — áp dụng cả cho nút **● Nói**.

### Giữ nguyên
- Lời nhắc gốc của chế độ Tự học, Việc chung, Làm với file không đổi — phần hướng dẫn nghe chỉ được thêm vào cuối khi
  tính năng đang bật. Nút **● Nói** vẫn nhận tiếng Việt như cũ.

## 2.4.0

### Mới
- **Nén trí nhớ** — trò chuyện lâu ngày không làm AI chậm và nặng thêm nữa:
  - Mỗi 7 ngày (hoặc sớm hơn khi trò chuyện quá dài), tin nhắn cũ — ngoài khoảng 40 tin gần nhất — được tóm theo
    từng tuần thành **nhật ký ký ức**, chỉ giữ ý chính: bạn nhờ gì, kết quả ra sao, hẹn gì, chuyện đáng nhớ
    (ví dụ "05/10: Thanh nhờ mở nhạc chill lúc làm báo cáo"). Trợ lý đọc nhật ký này khi trò chuyện nên vẫn nhớ
    chuyện cũ. Điều đáng nhớ lâu dài được thêm vào trí nhớ.
  - Trí nhớ về bạn quá dài thì gộp ý trùng, giữ ý mới nhất, bỏ ý vụn vặt; điều bạn **tự ghi** được giữ nguyên;
    có bản dự phòng `memory.bak.json`.
  - Nhật ký dài thì các tuần cũ được gộp thành tóm tắt theo tháng.
  - Tin nhắn gốc chuyển sang thư mục `chat_archive` (vẫn trên máy). `log.txt` lớn quá 1 MB thì chuyển sang
    `log.old.txt`.
  - Cài đặt → Về bạn: bật / tắt tự nén, nút **Nén ngay**, **Xem nhật ký ký ức**.
- **Mini game** (trang Đồng hành → Góc vui chơi, hoặc chuột phải vào nhân vật → Mini game):
  - **Nông trại**: 6 ô đất, 6 loại cây (rau cải, cà chua, lúa, lá trà, dâu tây, cà phê), tưới nước cho lớn nhanh
    hơn, cây lớn cả lúc tắt app; thu hoạch vào kho, vào **bếp** nấu 6 món "nhà trồng" (cơm tấm, phở, trà sữa,
    sinh tố dâu…) — cho nhân vật ăn no và vui hơn đồ có sẵn, tăng thân thiết. Ruộng chín thì nhân vật nhắc.
  - **Tâng bóng**: nhân vật đỡ bóng bằng đầu theo chuột, bóng nhanh dần, có kỷ lục.
  - **Oẳn tù tì**: ai thắng 3 ván trước; nhân vật thỉnh thoảng "đoán ý" bạn.
  - **Cờ ca-rô**: bàn 12×12, 5 quân liền là thắng; 3 mức Dễ / Vừa / Khó, hai bên luân phiên đi trước.
  - Chơi xong (thắng hay thua) đều tăng thân thiết và tâm trạng (có giới hạn mỗi ngày), nhân vật phản ứng theo
    kết quả.

### Giữ nguyên
- Cho ăn đồ có sẵn, xoa đầu, chơi cùng, trò chuyện, giao việc… hoạt động như cũ.

## 2.3.1

### Sửa lỗi
- **Gõ tiếng Việt trong ô chat làm bật menu hệ thống** (Khôi phục / Di chuyển / … / Đóng), gõ tiếp là trúng *Đóng*
  và app tắt. Một số bộ gõ gửi kèm phím Alt khi gõ chữ; giờ cửa sổ Fishyu (và hộp thoại giao việc, xin phép) bỏ qua
  lệnh mở menu hệ thống từ bàn phím. Bấm chuột vào biểu tượng / chuột phải thanh tiêu đề vẫn mở menu như thường.
- **Lỗi "argument 2: TypeError: expected LP__RECT instance…" lặp lại mỗi 5 giây** trong nhật ký và bảng theo dõi.
  Hai phần của app khai báo khác nhau cho cùng một hàm Windows dùng chung; giờ mỗi phần dùng bản khai báo riêng.
  Lỗi này còn làm phần Đồng hành (nhắc nghỉ, hỏi thăm, chào hỏi) và việc nhân vật tự ẩn khi xem phim / chơi game toàn
  màn hình không chạy được — nay đã chạy lại.
- Lỗi lặp lại trong phần Đồng hành chỉ ghi vào nhật ký một lần.
- **Trợ lý gõ tiếng Việt có dấu bị nát khi bật bộ gõ** (Vietnamese Telex của Windows, Unikey…): chữ không dấu bị
  bộ gõ biến đổi, chữ có dấu dồn hết xuống cuối câu ("Cho bn, hin ti…ạạờảà"). Giờ mọi ký tự được gõ bằng sự kiện
  Unicode và bộ gõ được tạm tắt trong lúc trợ lý gõ (bật lại ngay sau đó) — không cần tự tắt Telex / Unikey nữa.
- **Lỗi "Không tìm thấy model… HTTP 404" lặp mỗi vài giây, việc không chạy**: key sai hoặc model không còn ở nhà
  cung cấp thì trước đây trợ lý cứ thử lại tới hết số bước. Giờ thử thêm 2 lần (phòng trục trặc tạm), vẫn lỗi thì
  dừng việc, tạm dừng hàng đợi và hiện thông báo kèm nút **Mở Kết nối AI** để chọn model khác.

## 2.3.0

Từ một app "chat với AI" thành người bạn đồng hành: làm việc chính xác hơn, để ý bạn đang làm gì, hỏi thăm,
nhắc nghỉ, có cảm xúc và tương tác như thú ảo.

### Mới
- **Chế độ Làm với file**: chọn một thư mục, trợ lý đọc thẳng file
  chữ, CSV, **Excel** (cả công thức) và **Word**, tìm chữ trong các file, sửa file và chạy đoạn **Python** (có sẵn
  openpyxl, python-docx, Pillow — bản exe không cần cài Python). Chính xác hơn nhìn màn hình rất nhiều.
  - **Hỏi trước mỗi thay đổi**: hộp thoại xin phép hiện diff (dòng thêm / bỏ) hoặc toàn bộ đoạn code, cảnh báo khi
    code xoá / đổi tên file, chạy chương trình khác, kết nối mạng hay đụng ra ngoài thư mục. Từ chối kèm góp ý thì
    trợ lý sửa cách làm.
  - **Tự sao lưu** cả thư mục trước thay đổi đầu tiên; nút **Khôi phục file như trước khi làm** ở mục Công việc
    (trạng thái hiện tại cũng được sao lưu thêm, đổi ý vẫn lấy lại được).
  - Không bao giờ đọc / ghi ngoài thư mục đã chọn; code chạy có giới hạn thời gian, bấm Dừng là dừng ngay.
- **Việc chung đọc cấu trúc giao diện** (UI Automation, như Microsoft UFO): trợ lý biết danh sách nút, ô nhập, mục
  chọn trong vùng làm việc và bấm / điền / chọn theo số thứ tự thay vì đoán toạ độ — điền form đúng từng chữ, không
  phụ thuộc bộ gõ. App không hỗ trợ thì tự quay về cách nhìn ảnh như cũ. Không bao giờ điền ô mật khẩu.
- **Trang Đồng hành**:
  - **Chỉ số nhân vật** kiểu thú ảo: tâm trạng, năng lượng, no bụng, thân thiết (Mới quen → Tri kỷ), số ngày bên
    nhau. Cho ăn (8 món, món khoái khẩu theo sở thích nhân vật), xoa đầu, chơi cùng. Chỉ số ảnh hưởng cách nhân vật
    nói chuyện và cử chỉ.
  - **Tập trung (Pomodoro)** 25/5/15 phút (đổi được): nhân vật ngồi "làm cùng" trong lúc bạn tập trung, cổ vũ khi
    xong lượt, gọi khi hết giờ nghỉ.
  - **Hôm nay bạn dùng máy**: thời gian theo từng chương trình và cửa sổ dùng nhiều nhất. Chỉ ghi **tên cửa sổ +
    thời gian**, lưu trên máy 14 ngày, không chụp màn hình, không ghi phím; cửa sổ ẩn danh và cửa sổ có chữ
    "mật khẩu / ngân hàng / đăng nhập" không bị ghi tên. Tắt / xoá được.
  - **Nhắc nhở**: chào buổi sáng, chào khi bạn quay lại, nhắc nghỉ sau N phút liên tục (có nút *Nghỉ 5 phút* /
    *Để sau*), nhắc uống nước, nhắc đi ngủ khi đã khuya.
  - **AI hỏi thăm** (tắt / thỉnh thoảng / vừa / hay hỏi): thỉnh thoảng nhìn bạn đang làm gì để hỏi han, gợi ý
    nghỉ, hoặc đề xuất làm giúp (kèm nút *Giao việc này*). Không làm phiền khi trợ lý đang làm việc, khi bạn xem phim /
    chơi game toàn màn hình, đang họp / gọi video, hoặc đang tập trung.
  - Trò chuyện cũng biết trạng thái nhân vật và việc bạn đang làm (tắt được việc gửi tên cửa sổ cho AI).
- **Nhân vật nổi tương tác nhiều hơn**: rê chuột qua lại trên đầu = xoa đầu, bấm vào người = chọc (chọc liên tục là
  dỗi), menu chuột phải có Cho ăn / Xoa đầu / Chơi cùng / Tập trung; rảnh rỗi thì tự vươn vai, ngáp, nhảy nhót theo
  tâm trạng.
- **7 hoạt ảnh mới** cho chú cá Fishyu: `pat`, `poke`, `eat`, `dance`, `cheer`, `stretch`, `yawn`. Gói nhân vật
  thêm được các trạng thái này (thiếu thì dùng trạng thái gần giống) và **câu nói riêng** (`lines`) cho từng tình
  huống — xem [docs/SKIN_FORMAT.md](docs/SKIN_FORMAT.md).
- **Giọng nói**: đọc to câu trả lời bằng giọng tiếng Việt tự nhiên (Hoài My / Nam Minh; mất mạng thì dùng giọng
  của Windows), nhân vật nhép miệng theo; nút **● Nói** cạnh nút Gửi để nói thay vì gõ (Gemini, hoặc Whisper với API
  kiểu OpenAI). Tắt mặc định — bật trong Cài đặt → Giọng nói.

### Thay đổi
- Trò chuyện có thể đề xuất việc ở chế độ Làm với file (bạn chọn thư mục khi giao).
- Kiểm tra trên Windows mỗi lần đẩy code giờ chạy thử cả `Fishyu.exe` đã đóng gói: chạy code Python, đọc giao diện
  bằng UI Automation, thư viện giọng nói.

### Giữ nguyên
- Tự học, Việc chung (nhìn màn hình), hàng đợi, thông báo nổi, gói nhân vật, chế độ Chill / Làm việc hoạt động như cũ.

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
