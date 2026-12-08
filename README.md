<p align="center"><img src="assets/fishyu.png" width="96" alt=""></p>

<h1 align="center">Fishyu Hoshi</h1>

<p align="center">
  DỰ ÁN ĐANG TRONG QUÁ TRÌNH PHÁT TRIỂN/ PROJECT IN DEVELOPMENT!!!
  Trợ lý AI trên Windows: làm việc thay bạn trên màn hình, trong trình duyệt hoặc trên file,
  và là một chú cá voi nhỏ luôn ở cạnh nhắc bạn nghỉ ngơi.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0077B6?style=flat-square&logo=windows&logoColor=white">
  <img src="https://img.shields.io/badge/Python-3.10+-0096C7?style=flat-square&logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/License-MIT-48CAE4?style=flat-square">
</p>

| Trò chuyện | Công việc (giao diện tối) |
|---|---|
| ![Trò chuyện](docs/tro-chuyen.png) | ![Công việc](docs/cong-viec-toi.png) |

## Tính năng

- **Giao việc bằng lời**: nhập liệu, soạn văn bản, trả lời tin nhắn, dọn bảng tính, các thao tác click lặp lại. Có hàng đợi, hẹn giờ, lặp lại hằng ngày. Gặp thao tác không hoàn tác được (gửi, xoá, thanh toán) thì trợ lý dừng lại hỏi bạn.
- **Trình duyệt ngầm**: việc trên web chạy trong một trình duyệt riêng nằm ngoài màn hình, không đụng chuột và bàn phím của bạn. Cần đăng nhập hay captcha thì cửa sổ tự hiện ra.
- **Làm với file**: đọc và sửa Excel, Word, CSV, chạy Python để tổng hợp số liệu. Mỗi thay đổi đều xin phép trước, tự sao lưu và khôi phục bằng một nút.
- **Bấm chính xác**: đọc cấu trúc giao diện (UI Automation) và phần tử trên trang để bấm theo số thay vì đoán toạ độ; tự đo và bù độ lệch.
- **Nghe được**: nghe tiếng máy phát ra (bài nghe, video, tin nhắn thoại) hoặc đọc thẳng file ghi âm.
- **Người bạn đồng hành**: nhân vật 2D có tính cách và trí nhớ, Pomodoro, nhắc nghỉ, nhắc uống nước, mini game (nông trại, cờ ca-rô, oẳn tù tì). Đổi nhân vật bằng gói `.fishyu` ([định dạng gói](docs/SKIN_FORMAT.md)).

| Làm với file: xin phép trước mỗi thay đổi | Đồng hành |
|---|---|
| ![Xin phép](docs/xin-phep.png) | ![Đồng hành](docs/dong-hanh.png) |

<details><summary>Thêm ảnh</summary>

![Gói nhân vật](docs/goi-nhan-vat.png)
![Bảng theo dõi](docs/bang-theo-doi.png)
![Mini game](docs/mini-game.png)
![Thông báo nổi](docs/thong-bao.png)
</details>

## Tải về

Vào [Releases](../../releases), tải `FishyuHoshi.exe` bản mới nhất. Không cần cài Python.

> Windows SmartScreen có thể cảnh báo vì file chưa ký số. Chọn **More info → Run anyway**.

## Bắt đầu

1. **Kết nối AI**: chọn nhà cung cấp (Gemini, hoặc bất kỳ dịch vụ tương thích OpenAI như OpenRouter, Groq), dán key, chọn model **đọc được ảnh**, bấm *Kiểm tra key*.
2. **Cài đặt → Người bạn của bạn**: điền tên bạn, đặt tên và tính cách cho trợ lý.
3. **Chọn vùng làm việc**: kéo khung bao cửa sổ cần làm. AI chỉ thấy và chỉ bấm trong khung này.
4. Giao việc ở mục **Công việc** hoặc nhờ trong **Trò chuyện**. Bấm **F8** để dừng bất cứ lúc nào.

## Quyền riêng tư

- Mọi dữ liệu (cấu hình, trò chuyện, trí nhớ, công việc) lưu trên máy trong `%APPDATA%\AutoStudy\`.
- Ảnh màn hình chỉ gửi tới nhà cung cấp AI bạn chọn và không được lưu lại. Ô mật khẩu không bao giờ được đọc hay gõ vào.
- Phần Đồng hành chỉ ghi tên cửa sổ và thời gian, không ghi phím; tắt được trong Cài đặt.
- Gói miễn phí của Gemini có thể dùng dữ liệu gửi lên để cải thiện model, đừng để thông tin nhạy cảm trong vùng chụp.

Hãy dùng app cho việc của chính bạn và theo đúng quy định của nơi bạn học, làm việc.

## Phát triển

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python app.py          # chạy từ mã nguồn
build.bat              # đóng gói ra dist\FishyuHoshi.exe
```

Lịch sử thay đổi xem ở [CHANGELOG.md](CHANGELOG.md).

## Giấy phép

[MIT](LICENSE) © 2026 Vu Tat Thanh (thanhhfishyu)
