# Fishyu Hoshi — trợ lý & đồng nghiệp AI trên Windows

Fishyu Hoshi (trước đây là **Fishyu-ED**, và trước nữa là **AutoStudy**) là một app Windows dùng AI để **làm việc thay bạn** — trên màn hình (nhìn vào
một vùng bạn chọn rồi click, kéo thả, gõ phím như người thật) hoặc **thẳng trên file** trong một thư mục — và là
**người bạn đồng hành** luôn ở cạnh: để ý bạn làm việc bao lâu, nhắc nghỉ, hỏi thăm, cùng bạn tập trung.

**Mới ở bản 3.1 — làm ngầm trên trình duyệt**
- Chế độ **Trình duyệt ngầm**: việc trên web (bài học, bài kiểm tra, form, Gmail, tra cứu…) chạy trong một trình
  duyệt **riêng** của trợ lý (Edge / Chrome có sẵn trên máy) nằm ngoài màn hình. Trợ lý **không đụng chuột, bàn phím**
  — bạn cứ edit video, chơi game, làm việc khác.
- Trợ lý bấm / gõ / chọn / kéo thả **theo đúng phần tử trên trang** (số id vẽ lên ảnh) nên chính xác hơn nhìn màn hình;
  gõ tiếng Việt có dấu đúng từng chữ, không dính bộ gõ; tự theo tab mới; đọc được chữ cả trang.
- Nghe ngầm: trình duyệt của trợ lý bị tắt tiếng với bạn; khi cần nghe, app thu tiếng ngay trong trang (hoặc tải
  thẳng file âm thanh) — không lẫn với âm thanh bạn đang dùng.
- Cần đăng nhập / captcha thì cửa sổ trình duyệt tự hiện ra cho bạn làm, xong lại lui về ngầm. Đăng nhập được nhớ.
- Bảng theo dõi có ảnh trang trợ lý đang làm và nút **🌐 Xem** để kéo trình duyệt ra màn hình bất cứ lúc nào.

**Mới ở bản 3.0 — Fishyu Hoshi**
- **Đổi tên** thành Fishyu Hoshi (file `FishyuHoshi.exe`, icon có thêm ngôi sao). Dữ liệu, cài đặt, trò chuyện của
  bản cũ giữ nguyên; biểu tượng cũ ngoài Desktop / Start Menu tự trỏ sang bản mới. Chú cá trợ lý vẫn tên Fishyu.
- **Bấm trúng hơn**:
  - Cú bấm của AI không còn rơi vào bảng theo dõi / thông báo của app nằm đè lên chỗ cần bấm (AI không nhìn thấy
    chúng vì chúng được ẩn khỏi ảnh chụp, nên trước đây bấm vào đó là trượt).
  - Ảnh bước sau có **vòng đỏ** đánh dấu chỗ vừa bấm — AI thấy mình lệch bao nhiêu và tự chỉnh.
  - Việc chung: nút / ô đọc được được **đánh số lên ảnh**, AI bấm theo số thay vì đoán toạ độ; bấm sát mép một nút
    thì tự kéo vào giữa nút.
  - Model trả toạ độ theo pixel của ảnh thay vì thang 0–1000 → app tự nhận ra và đổi lại.
  - **Kéo thả** vào ô nhỏ mà không ăn → tự kéo lại, thả ở vài điểm quanh ô đích; điểm nào ăn thì **ghi nhớ** cho
    app / trang web đó và lần sau thử trước.
  - Nút **Kiểm tra AI bấm có chuẩn không** (Kết nối AI): đo lệch do máy (phóng to màn hình…) hay do model, model có
    viết toạ độ ngược [y, x] / theo pixel không — có thì app tự chỉnh cho model đó.
- **Nghe chắc hơn**: nghe mọi loa / tai nghe cùng lúc (trình duyệt phát ra thiết bị khác thiết bị mặc định vẫn nghe
  được), đang phát sẵn thì không bấm nút phát nữa (bấm sẽ thành tạm dừng), âm lượng nhỏ vẫn nhận, chờ được khoảng
  lặng dài giữa các câu, nhật ký ghi rõ thiết bị và độ to.

**Mới ở bản 2.5**
- **Nghe được tiếng máy tính phát ra** — bài nghe ("nghe và chọn đáp án"), video, tin nhắn thoại, chính tả: trợ lý
  bấm phát, nghe tới khi hết (tự dừng khi im lặng vài giây), đọc bản chép lời rồi làm tiếp. Chỉ nghe **loa / tai
  nghe**, không bật micro; chỉ nghe khi việc cần.
- **Nghe file ghi âm** — ở chế độ Làm với file, trợ lý đọc thẳng file `.mp3`, `.wav`, `.ogg`, `.flac`… (không cần
  phát, nhanh hơn nghe thật): ví dụ nghe file họp rồi viết biên bản.

**Mới ở bản 2.4**
- **Nén trí nhớ** — trò chuyện lâu ngày được tóm thành *nhật ký ký ức* (mỗi 7 ngày, chỉ giữ ý chính), trí nhớ trùng
  lặp được gộp lại: AI vẫn nhớ chuyện cũ mà nhẹ và nhanh hơn. Xem / nén ngay trong Cài đặt → Về bạn.
- **Mini game** — Nông trại (trồng rau, nấu món cho nhân vật ăn), Tâng bóng, Oẳn tù tì, Cờ ca-rô 1 đấu 1. Chơi để
  tăng thân thiết.

![Mini game: nông trại, cờ ca-rô, oẳn tù tì](docs/mini-game.png)

**Mới ở bản 2.3**
- **Làm với file** — như Codex / Claude Code nhưng cho việc văn phòng: trợ lý đọc thẳng Excel (cả công thức), Word,
  CSV, văn bản; sửa file và chạy đoạn Python để tổng hợp, tính toán, đổi định dạng… **Mỗi thay đổi đều hỏi bạn
  trước** (xem diff / code, cảnh báo thao tác nguy hiểm), **tự sao lưu** thư mục và **khôi phục** bằng một nút.
- **Bấm đúng hơn trên màn hình** — Việc chung đọc cấu trúc giao diện của app (UI Automation): biết nút, ô nhập, mục
  chọn nào đang có và bấm / điền theo số thứ tự thay vì đoán toạ độ.
- **Đồng hành** — chỉ số nhân vật (tâm trạng, năng lượng, no bụng, thân thiết), cho ăn / xoa đầu / chơi cùng;
  **Pomodoro** nhân vật ngồi làm cùng; **để ý cửa sổ bạn đang dùng** (chỉ tên + thời gian, lưu trên máy) để nhắc
  nghỉ, nhắc uống nước, nhắc đi ngủ, và **AI thỉnh thoảng hỏi thăm / gợi ý làm giúp**.
- **Nhân vật tương tác** — rê chuột trên đầu để xoa, bấm để chọc, 7 hoạt ảnh mới (xoa đầu, giật mình, ăn, nhảy,
  cổ vũ, vươn vai, ngáp), tự làm trò khi rảnh theo tâm trạng.
- **Giọng nói** — đọc to câu trả lời bằng giọng tiếng Việt tự nhiên, nhân vật nhép miệng theo; nút **● Nói** để nói
  thay vì gõ.

**Từ các bản trước**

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

| Làm với file: xin phép trước mỗi thay đổi | Đồng hành: chỉ số, tập trung, nhắc nghỉ, hỏi thăm |
|---|---|
| ![Xin phép](docs/xin-phep.png) | ![Đồng hành](docs/dong-hanh.png) |

<details><summary>7 hoạt ảnh tương tác mới của chú cá Fishyu</summary>

![Hoạt ảnh mới](docs/hoat-anh-moi.png)
</details>

![Thông báo nổi tự tìm chỗ trống, né vùng làm việc (khung đỏ)](docs/thong-bao.png)

## Tải về

Vào mục [Releases](../../releases) và tải `FishyuHoshi.exe` của bản mới nhất (bản 2.x tên `Fishyu.exe`). File chạy độc lập, không cần cài Python.

> Windows Defender / SmartScreen có thể cảnh báo vì exe chưa ký số và có điều khiển chuột/bàn phím.
> Chọn "More info → Run anyway" hoặc thêm vào ngoại lệ.

Bản 1.x (AutoStudy) vẫn được giữ nguyên ở nhánh [`v1`](../../tree/v1).

## Tự đóng gói từ mã nguồn

1. Cài **Python 3.10+** từ python.org (tick "Add Python to PATH").
2. Nhấp đúp `build.bat` → chờ vài phút → có `dist\FishyuHoshi.exe`.
   - Muốn chạy thẳng mã nguồn không cần đóng gói: nhấp đúp `run.bat`.
3. Mỗi khi tạo Release trên GitHub, workflow `.github/workflows/release.yml` tự đóng gói `FishyuHoshi.exe` trên Windows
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
4. Không cần tắt bộ gõ tiếng Việt: khi trợ lý gõ, app gửi từng ký tự dạng Unicode và tạm tắt bộ gõ (Telex của
   Windows). Riêng Unikey / EVKey ở chế độ bắt phím đặc biệt, nếu thấy chữ vẫn sai thì chuyển sang E khi giao việc.
5. Giao việc ở mục **Công việc**, nhờ trong **Trò chuyện**, hoặc bấm **Bắt đầu tự học**. Dừng bất cứ lúc nào bằng
   **F8** hoặc nút *Dừng* (F8 cũng tạm dừng hàng đợi).

### Chọn chế độ khi giao việc

| Chế độ | Dùng khi | Cách làm |
|---|---|---|
| **Trình duyệt ngầm** | việc trên web: bài học / bài kiểm tra online, form, Gmail, tra cứu, mạng xã hội… | trình duyệt riêng chạy nền, thao tác theo phần tử trên trang — **không đụng chuột / bàn phím**, bạn vẫn dùng máy |
| **Việc chung** | việc trong một app trên màn hình: điền form, trả lời tin nhắn, soạn thư, click lặp lại… | nhìn vùng màn hình + đọc cấu trúc giao diện, dùng chuột / bàn phím |
| **Làm với file** | việc với file trong một thư mục: tổng hợp Excel, viết báo cáo từ số liệu, sửa hàng loạt văn bản, đổi tên / sắp xếp file… | đọc file, sửa file, chạy Python — **hỏi duyệt từng thay đổi**, tự sao lưu |
| **Tự học** | bài học, bài kiểm tra trực tuyến | như bản 1.x |

Việc trên web thì nên chọn **Trình duyệt ngầm**; việc với file thì **Làm với file**: cả hai nhanh, chính xác, không
đụng tới chuột, nhân vật nổi vẫn ở lại chơi cùng bạn trong lúc trợ lý làm.

**Trình duyệt ngầm — lần đầu dùng:** Cài đặt → *Trình duyệt của trợ lý* → **Mở để đăng nhập / xem**, đăng nhập các
trang cần dùng (Azota, Google…) rồi bấm **Ẩn đi**. Từ đó, khi giao việc chọn *Trình duyệt ngầm* và dán địa chỉ trang bắt
đầu. Hồ sơ trình duyệt này tách biệt với Edge / Chrome bạn đang dùng.

### Viết yêu cầu sao cho trợ lý làm tốt

Nói rõ **làm gì**, **ở đâu**, **xong thì thế nào là đạt**, và điều **không được làm**. Ví dụ:

> Trong file Excel đang mở, điền cột "Thành tiền" = Số lượng × Đơn giá cho mọi dòng có dữ liệu, rồi Ctrl+S.
> Dòng nào thiếu đơn giá thì hỏi mình, đừng tự điền.

> Mở Gmail, soạn thư cảm ơn chị Lan vì đã đặt hàng hôm qua, giọng thân thiện, ký tên Thanh. Lưu nháp, KHÔNG gửi.

> (Làm với file) Gộp các file bán hàng tháng 7, 8, 9 trong thư mục thành một file "Tong_hop_Q3.xlsx": mỗi tháng
> một sheet, thêm sheet "Tổng" theo từng sản phẩm. Không sửa file gốc.

## Cách hoạt động

Mỗi bước: chụp vùng → gửi ảnh + yêu cầu + nhật ký các bước trước cho AI → AI trả JSON gồm tối đa 6 thao tác
(`click`, `double_click`, `right_click`, `drag`, `type`, `key`, `scroll`, `wait`, `listen`, và với Việc chung thêm
`open_app` / `switch_app`, `click_element` / `set_text` / `select_element` theo số thứ tự phần tử giao diện) và
trạng thái → app thực hiện → lặp lại.

**Ảnh gửi AI** ghi kèm kích thước và nhắc toạ độ là thang 0–1000 (không phải pixel). Chỗ vừa bấm / kéo ở bước trước
được vẽ vòng đỏ có số thứ tự; ở Việc chung, nút / ô đọc được qua UI Automation được đánh số vàng khớp với danh sách
id. Lúc bấm, cửa sổ của app (bảng theo dõi, thông báo, nhân vật — vốn ẩn khỏi ảnh chụp) được cho bấm xuyên qua.
Kéo thả xong mà ô nguồn / ô đích không đổi gì thì app kéo lại, thả lệch 8–16 px quanh đích (tối đa 4 lần), ghi nhớ
chỗ lệch ăn được theo chương trình (với trình duyệt: theo tên trang).

**Nghe** (`listen`): app bắt đầu ghi âm thanh đầu ra của Windows (WASAPI loopback, mọi loa / tai nghe cùng lúc),
nếu chưa có tiếng *thì* mới bấm nút phát AI chỉ định (đang phát sẵn thì không bấm — bấm sẽ thành tạm dừng), ghi tới
khi âm thanh dừng ~5 giây hoặc hết thời gian tối đa (mặc định 180 giây), chuyển
thành chữ bằng chính nhà cung cấp AI bạn chọn (Gemini, hoặc Whisper với API kiểu OpenAI; proxy không có Whisper thì
gửi âm thanh vào model chat), rồi đưa bản chép lời — đúng ngôn ngữ đang nói, không dịch — vào nhật ký bước cho AI.
Trong lúc nghe, giọng đọc của Fishyu tạm dừng và thông báo của app chờ nghe xong mới hiện để không lẫn vào. Ở Làm
với file, `read_file` trên file âm thanh trả về bản chép lời (tối đa ~15 MB với Gemini, 25 MB với API kiểu OpenAI).

**Làm với file** không chụp màn hình: mỗi bước AI gọi tối đa 4 công cụ — `list_dir`, `read_file`, `search` (chỉ
đọc, không cần hỏi) và `write_file`, `edit_file`, `run_python` (thay đổi — luôn chờ bạn bấm *Cho phép*). Kết quả
công cụ quay lại cho AI ở bước sau. Đoạn Python chạy bằng chính `FishyuHoshi.exe --run-script` (bản exe không cần cài
Python), thư mục hiện tại là thư mục làm việc, có giới hạn thời gian; app báo lại những file được tạo / sửa / xoá.

| Chế độ | Trạng thái AI trả về |
|---|---|
| Tự học | `working`, `next_clicked` (đã sang trang), `all_done`, `blocked` |
| Việc chung / Làm với file | `working`, `need_user` (hỏi bạn, kèm `question`), `done` (kèm `report`), `blocked` |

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
- Làm với file: chỉ đọc / ghi bên trong thư mục đã chọn; mọi thay đổi chờ bạn duyệt; cả thư mục được sao lưu vào
  `%APPDATA%\AutoStudy\backups\` trước thay đổi đầu tiên (thư mục quá lớn thì sao lưu từng file được sửa); file đang
  mở trong Excel / Word không bị ghi đè; bấm Dừng là đoạn code đang chạy bị dừng ngay.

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
| Kiểm tra AI bấm có chuẩn không | Kết nối AI → Tốc độ & chất lượng. Đo độ lệch của máy và của model đang chọn (gọi AI 3 lần), tự chỉnh nếu model viết toạ độ kiểu khác. |
| Bấm chính xác | Cài đặt → Khi làm việc: vòng đỏ chỗ vừa bấm, đánh số nút / ô lên ảnh, kéo thả trượt thì tự thử quanh ô đích (đều bật mặc định). |
| Thông báo nổi | Bật/tắt, thời gian tự ẩn, có báo tiến độ hay không, âm báo, báo khi trợ lý trả lời lúc bạn ở cửa sổ khác. |
| UI Automation | Việc chung đọc cấu trúc giao diện để bấm / điền chính xác (bật mặc định). |
| Nghe âm thanh máy phát | Cho trợ lý nghe loa / tai nghe khi việc cần (bật mặc định), nghe tối đa bao nhiêu giây mỗi lần (mặc định 180). |
| Đồng hành (trang riêng) | Mức AI hỏi thăm, nhắc nghỉ sau bao nhiêu phút, nhắc uống nước / đi ngủ, để ý cửa sổ, cho AI biết tên cửa sổ hay chỉ tên chương trình, thời lượng Pomodoro. |
| Giọng nói | Đọc to câu trả lời (tắt mặc định), giọng Hoài My / Nam Minh, tốc độ, đọc cả lời nhắc, nói xong gửi luôn, model nghe cho API kiểu OpenAI. |

## Dữ liệu của bạn

Mọi thứ lưu trên máy, trong `%APPDATA%\AutoStudy\` (giữ tên cũ để bản 2.x đọc lại được cấu hình của bản 1.x):
`config.json` (cấu hình, kể cả API key dạng chữ thường), `tasks.json` (công việc), `chat.json` (trò chuyện),
`memory.json` (những gì trợ lý nhớ về bạn; `memory.bak.json` là bản trước lần gộp gần nhất), `journal.json`
(nhật ký ký ức), `chat_archive\` (tin nhắn gốc đã nén), `farm.json` (nông trại), `skins\` (gói nhân vật đã cài),
`log.txt` (nhật ký; bản cũ ở `log.old.txt`), `drag_tips.json` (chỗ thả lệch đã học cho từng app / trang),
`browser\` (hồ sơ trình duyệt của trợ lý: cookie, đăng nhập, lịch sử của các trang trợ lý mở — xoá thư mục này là đăng
xuất hết),
`companion.json` (chỉ số nhân vật, số lượt tập trung), `activity.json` (thời gian dùng từng chương trình / cửa sổ,
giữ 14 ngày), `backups\` (bản sao lưu của chế độ Làm với file), `scripts\` (các đoạn code đã chạy, giữ 60 đoạn gần
nhất), `voice\` (âm thanh tạm).
Khi bật, tên các cửa sổ đang mở được gửi kèm cho AI lúc làm Việc chung (tắt trong Cài đặt).
Ở chế độ Trình duyệt ngầm, AI chỉ thấy trang trong trình duyệt riêng của nó (ảnh trang, danh sách nút / ô, địa chỉ,
tên các tab) — không thấy màn hình hay cửa sổ khác của bạn. Ô mật khẩu không bao giờ được đọc hay gõ vào.
Ở chế độ Chill, nhân vật nổi chỉ biết **lúc** bạn gõ phím để quay xuống nhìn bàn phím — không ghi lại phím nào,
không gửi đi đâu; tắt được trong Cài đặt. Ảnh màn hình chỉ gửi cho nhà cung cấp AI bạn chọn, không lưu lại.
Phần Đồng hành chỉ ghi **tên cửa sổ và thời gian** (không chụp màn hình, không ghi phím; cửa sổ ẩn danh và cửa sổ
có chữ "mật khẩu / ngân hàng / đăng nhập" không bị ghi tên). Khi trò chuyện / hỏi thăm, AI được biết tóm tắt này —
tắt ô *Cho AI biết tên cửa sổ* thì AI chỉ biết tên chương trình; tắt hẳn *Để ý cửa sổ* thì không ghi gì. Khi bật
giọng nói, câu được đọc gửi tới dịch vụ giọng đọc của Microsoft Edge; khi bấm *Nói*, đoạn ghi âm gửi tới nhà cung
cấp AI bạn chọn để chuyển thành chữ. Khi trợ lý **nghe** (bài nghe, video, file ghi âm), chỉ tiếng máy phát ra
trong lúc nghe được ghi — không bật micro — và gửi tới nhà cung cấp AI bạn chọn để chuyển thành chữ; bản ghi giữ
trong bộ nhớ rồi bỏ, không lưu thành file. Mọi tiếng trên máy lúc đó đều lọt vào (cả nhạc, chuông tin nhắn), nên
đừng mở thứ riêng tư trong lúc trợ lý đang nghe; tắt hẳn ở Cài đặt → Khi làm việc.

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
| `agent.py` | Vòng lặp chụp → hỏi AI → thao tác, chế độ Tự học, Việc chung và Làm với file, hỏi lại / xin duyệt |
| `filetools.py` / `script_runner.py` / `approve.py` | Làm với file: công cụ đọc / sửa, sao lưu & khôi phục, chạy Python, hộp thoại xin phép |
| `uia.py` | Đọc cấu trúc giao diện (UI Automation) và bấm / điền theo phần tử |
| `companion.py` / `companion_page.py` / `stats.py` / `focus.py` / `activity.py` | Đồng hành: quy tắc nhắc nhở & hỏi thăm, trang Đồng hành, chỉ số nhân vật, Pomodoro, ghi thời gian dùng máy |
| `voice.py` / `voice_ui.py` | Đọc to (Edge TTS / SAPI), ghi âm và chuyển giọng nói thành chữ |
| `journal.py` / `journal_ui.py` | Nén trí nhớ: tóm trò chuyện cũ thành nhật ký ký ức, gộp trí nhớ, xoay vòng log |
| `games.py` / `games_ui.py` | Mini game: nông trại & bếp, tâng bóng, oẳn tù tì, cờ ca-rô |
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
