# Định dạng gói nhân vật Fishyu (`.fishyu`)

Gói nhân vật đổi **hình nhân vật, hoạt ảnh, màu giao diện và (tuỳ chọn) tính cách** của trợ lý.
Mọi gói dùng **chung một bộ tên trạng thái**, nên đổi nhân vật A sang nhân vật B chỉ là chọn gói khác —
giống thay áo: dáng người (khung trạng thái) giữ nguyên, chỉ cái áo (hình vẽ) thay đổi.

Cách nhanh nhất để bắt đầu: trong app vào **Giao diện → Tạo gói mẫu để vẽ…**. App xuất một thư mục đầy đủ
(khung hình của cá voi Fishyu + `skin.json` điền sẵn + `HUONG_DAN.md`), bạn chỉ cần vẽ đè ảnh rồi
**Thêm từ thư mục**.

## Cấu trúc

```
skin.json            mô tả gói (bắt buộc với gói đầy đủ; thiếu thì app tự tạo từ tên thư mục)
avatar.png           mặt nhân vật, vuông 256×256 — hiện trong chat, thanh bên, thông báo (tuỳ chọn)
icon.png             icon app 256×256 — cửa sổ, taskbar, lối tắt khi chạy từ mã nguồn (tuỳ chọn)
preview.png          ảnh xem trước (tuỳ chọn)
idle/00.png 01.png … trạng thái "đứng chờ" — BẮT BUỘC
talk/  think/  work/  happy/  sad/  ask/  sleep/  wave/
walk/  climb/  fall/  land/  drag/  type/  sit/      ← nhân vật nổi trên màn hình (chế độ Chill), tuỳ chọn
pat/  poke/  eat/  dance/  cheer/  stretch/  yawn/   ← tương tác (xoa đầu, chọc, cho ăn…), tuỳ chọn
khung_can_chinh.png  tong_quan_trang_thai.png  ← chỉ có trong gói mẫu, để tham khảo khi vẽ
```

File `.fishyu` chỉ là file **.zip đổi đuôi**. Nén cả thư mục hay nén phần bên trong đều được — app tự tìm
`skin.json`. Trong app có nút **Đóng gói thư mục thành .fishyu…**. Khi cài, app chỉ lấy ảnh
(`.png .gif .webp .jpg`) và văn bản (`.json .txt .md`); mọi file khác bị bỏ qua.

## Trạng thái

| Tên | Khi nào hiện |
|---|---|
| `idle` | đứng chờ — **bắt buộc**, cũng là dự phòng cho mọi trạng thái còn thiếu |
| `talk` | vừa trả lời tin nhắn |
| `think` | đang chờ AI trả lời trong chat |
| `work` | đang làm việc trên máy (bảng theo dõi nổi, trang Trò chuyện) |
| `happy` | xong việc, được khen, vui |
| `sad` | gặp lỗi, bị kẹt, buồn |
| `ask` | đang hỏi bạn một câu (chờ bạn trả lời) |
| `sleep` | rảnh hơn 10 phút |
| `wave` | chào khi mở app / khi vừa đổi nhân vật |

### Trạng thái của nhân vật nổi (chế độ Chill) — đều tuỳ chọn

| Tên | Khi nào hiện | Thiếu thì dùng |
|---|---|---|
| `walk` | đi / chạy theo chuột trên mặt đất hoặc thanh tiêu đề cửa sổ | `idle` |
| `climb` | leo lên cạnh cửa sổ khi chuột ở trên cao | `walk` → `idle` |
| `fall` | rơi xuống (bước khỏi mép, bị thả ra, cửa sổ biến mất) | `drag` → `idle` |
| `land` | vừa rơi mạnh xuống chạm đất / thanh tiêu đề (chạy một lần, khoảng 0,75 giây) | `idle` |
| `drag` | bị bạn nhấc lên bằng chuột | `fall` → `idle` |
| `type` | nhìn xuống bàn phím khi bạn đang gõ | `work` → `idle` |
| `sit` | ngồi nghỉ khi chuột đứng yên một lúc | `idle` |

Nhân vật nổi dùng thêm `sleep` (rảnh lâu), `wave` (vừa hiện ra), `happy` / `sad` (khi Fishyu làm xong / bị kẹt việc),
`talk` (khi nói bong bóng hoặc đọc to), `work` (ngồi "làm cùng" lúc bạn đang tập trung).

### Trạng thái tương tác (bản 2.3) — đều tuỳ chọn

| Tên | Khi nào hiện | Thiếu thì dùng |
|---|---|---|
| `pat` | được xoa đầu (rê chuột qua lại trên đầu, hoặc bấm vào đầu) | `happy` |
| `poke` | bị chọc (bấm vào người) — nên vẽ chạy một lần (`"loop": false`) | `sad` |
| `eat` | đang ăn khi bạn cho ăn | `happy` |
| `dance` | nhảy múa khi chơi cùng, lúc đang rất vui | `happy` |
| `cheer` | cổ vũ khi bạn xong một lượt tập trung | `happy` |
| `stretch` | vươn vai — lúc rảnh, giờ nghỉ giải lao | `idle` |
| `yawn` | ngáp — khi mệt (năng lượng thấp) hoặc đã khuya | `sleep` |

### Hướng mặt
Chỉ cần vẽ nhân vật quay về **một** phía; khi đi về phía ngược lại app tự lật ảnh. Khai báo phía đã vẽ trong
`character.facing` (`"left"` hoặc `"right"`, mặc định `"right"`). Cá voi mẫu quay sang trái.
Với `climb`: vẽ nhân vật bám vào bức tường nằm **ở phía mặt nhân vật** đang quay tới (app lật ảnh để mặt nhân vật
luôn hướng vào cạnh cửa sổ đang leo).

Từng trạng thái có thể khai báo hướng riêng bằng `"facing"` trong mục của nó: `"left"`, `"right"`, hoặc `"front"`
cho tư thế **nhìn thẳng** — tư thế `front` không bao giờ bị lật (giữ đúng tay cầm đồ, màu mắt hai bên…). Ví dụ nhân vật
đứng nhìn thẳng nhưng đi bộ quay sang trái: `"character": {"facing": "left", "states": {"idle": {"frames": "idle",
"facing": "front"}, "walk": {"frames": "walk"}}}`.

## Quy tắc vẽ (để thay nhân vật không bị lệch)

- **PNG nền trong suốt, 512×512 px** cho mọi khung (1024×1024 cũng được, miễn mọi khung cùng kích thước).
  Ảnh lớn nhất 2048 px mỗi chiều.
- Nhân vật **đứng giữa, chân/đáy sát mép dưới**, giữ cùng vị trí ở mọi khung và mọi trạng thái.
- Mỗi trạng thái **6–16 khung**, đặt tên theo thứ tự (`00.png`, `01.png`, … — app sắp xếp theo số, nên
  `2.png` đứng trước `10.png`). Tối đa 120 khung mỗi trạng thái.
- Khung cuối nối mượt về khung đầu để lặp không bị giật.
- Nhân vật nổi trên màn hình làm nền trong suốt bằng cách bỏ các điểm ảnh gần như trong suốt (độ mờ dưới ~43%),
  nên **viền nhân vật nên rõ nét, tránh vùng mờ loang rộng** (bóng đổ mờ, hào quang mờ sẽ bị cắt).

### Mẹo với Figma
Mỗi khung là một Frame 512×512, nền trong suốt, đặt tên layer `idle/00`, `idle/01`, `talk/00`…
Chọn tất cả → Export **PNG 1x**: Figma tự tạo thư mục theo phần trước dấu `/`.

## `skin.json`

```json
{
  "format": 1,
  "id": "sakura",
  "name": "Sakura",
  "author": "Thanh",
  "version": "1.0",
  "description": "Cô bạn đồng nghiệp dịu dàng, mê bánh flan",
  "avatar": "avatar.png",
  "icon": "icon.png",
  "character": {
    "fps": 8,
    "facing": "right",
    "states": {
      "idle":  {"frames": "idle", "fps": 8},
      "talk":  {"sheet": "talk.png", "columns": 6, "rows": 1, "fps": 10},
      "think": {"gif": "think.gif"},
      "happy": {"frames": "happy/*.png", "fps": 12, "loop": false, "next": "idle"}
    }
  },
  "theme": {
    "default": "light",
    "colors": {"accent": "#e4579a"},
    "light":  {"accent_soft": "#fde8f1", "bubble_me": "#e4579a"},
    "dark":   {"accent": "#ff7ab8", "accent_soft": "#3a1f2d", "bubble_me": "#d94d8f"}
  },
  "persona": {
    "name": "Sakura",
    "pronouns": "em - anh",
    "personality": "Dịu dàng, hơi lém lỉnh, hay động viên",
    "likes": "Bánh flan, trà sữa, nghe nhạc lofi khi làm việc",
    "strengths": "Giỏi Excel, viết email khéo, nhớ lịch rất tốt",
    "bio": "Đến từ Đà Lạt, thích mưa",
    "greeting": "Anh về rồi! Hôm nay em giúp gì được nè?"
  },
  "lines": {
    "pat": ["Hihi, nhột quá {u} ơi!", "Xoa nữa đi mà~"],
    "poke": ["Ui! Anh chọc em làm gì đó?"],
    "hungry": ["Em đói rồi… cho em miếng bánh flan nha?"],
    "break": ["{u} ngồi {m} phút rồi đó, nghỉ chút đi anh!"]
  }
}
```

| Khoá | Ý nghĩa |
|---|---|
| `format` | phiên bản định dạng (hiện là `1`) |
| `id` | tên thư mục khi cài; bỏ trống thì lấy từ `name` |
| `character.states.<tên>` | nguồn khung hình của trạng thái — một trong ba kiểu dưới đây. Thư mục trùng tên trạng thái (`talk/`…) được nhận tự động dù không khai báo |
| `"frames": "idle"` hoặc `"idle/*.png"` | thư mục / mẫu tên các file PNG |
| `"sheet": "talk.png", "columns": 6, "rows": 1, "count": 6` | một ảnh spritesheet chia lưới đều (`count` khi ô cuối để trống) |
| `"gif": "think.gif"` | một GIF hoặc WebP động |
| `character.facing` | nhân vật trong ảnh quay mặt sang `"left"` hay `"right"` |
| `fps` | khung mỗi giây (1–60), mặc định 8 |
| `loop` / `next` | `loop: false` chạy một lần rồi chuyển sang trạng thái `next` (mặc định `idle`) |
| `facing` (trong từng trạng thái) | hướng của riêng trạng thái đó; `"front"` = nhìn thẳng, không lật |
| `theme.colors` | màu dùng cho cả sáng và tối; `theme.light` / `theme.dark` ghi đè riêng từng chế độ |
| `theme.default` | chế độ màu bật khi chọn gói (`light` / `dark`) |
| `persona` | tính cách đi kèm — khi chọn gói, app hỏi bạn có muốn dùng không |
| `lines` | câu nói riêng của nhân vật theo tình huống (bảng dưới); mỗi tình huống một danh sách, app chọn ngẫu nhiên |

### Câu nói riêng (`lines`)

Nhân vật mặc định có sẵn câu nói tiếng Việt cho mọi tình huống; gói có `lines` thì dùng câu của gói. Trong câu,
`{u}` là tên bạn; câu nhắc nghỉ dùng thêm `{m}` (số phút), câu nhắc ngủ dùng `{t}` (giờ hiện tại).

| Khoá | Tình huống |
|---|---|
| `pat` / `poke` / `annoyed` | được xoa đầu / bị chọc / bị chọc liên tục |
| `hungry` / `play` / `idle` | đói bụng / được chơi cùng / tự nói vu vơ lúc rảnh |
| `greet` / `welcome` | chào khi bạn bắt đầu ngày mới / khi bạn quay lại sau một lúc vắng |
| `break` / `water` / `sleep` | nhắc nghỉ giải lao / uống nước / đi ngủ khi khuya |
| `focus_start` / `focus_done` / `break_done` | bắt đầu lượt tập trung / xong lượt / hết giờ nghỉ |
| `task_done` | làm xong việc bạn giao |

Màu viết dạng `#rrggbb`. Khoá màu dùng được: `accent`, `accent_hover`, `accent_soft`, `on_accent`, `bg`,
`surface`, `surface2`, `hover`, `border`, `text`, `muted`, `faint`, `sidebar`, `bubble_me`, `bubble_me_text`,
`bubble_ai`, `bubble_ai_text`, `log_bg`, `success`, `warning`, `danger`, `info` (và các bản `_soft`).

## Gói tối giản

Chỉ cần một thư mục có `idle/` chứa vài PNG là đủ để thử — app tự đặt tên gói theo tên thư mục và dùng
`idle` cho mọi trạng thái. Bổ sung dần các thư mục trạng thái khác sau.
