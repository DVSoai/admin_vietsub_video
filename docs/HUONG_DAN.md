# Hướng dẫn dùng dashboard (có ảnh)

Quy trình mặc định **“Vietsub → Gói CapCut”**: tool lo tải, dịch, kiểm tra, che chữ gốc, logo và chuẩn bị gói; **bạn duyệt ở 3 cổng** và **xuất video trong CapCut Pro**.
Cài đặt lần đầu (`.env`, engine, Telegram): xem [README](../README.md#2-cài-và-chạy-lần-đầu).

> Ảnh chụp từ dữ liệu demo. Đường dẫn `D:\vietsub_jobs\…` chỉ là ví dụ.

## Tổng quan một job

| # | Bước | Ai làm | Ở đâu |
|---|---|---|---|
| 1 | Tạo job: dán link (ghi **Bộ phim** để các tập dùng chung mẫu). Link nhiều tập → mỗi tập một job (ô **Tập**, hoặc Telegram `tập 1-10`; để trống = cả bộ) | Bạn | Trang **Job** → *Job mới từ link*, hoặc gửi link cho bot Telegram |
| 2 | Tải video + phụ đề Trung có sẵn | Tool | — |
| 3 | Dịch, kiểm tra, tự sửa tên sai, dịch bù câu lỗi | Tool | — |
| 4 | **⏸ Duyệt phụ đề** | **Bạn** | Trang job / nút trên Telegram |
| 5 | Dò logo cũ, đặt dải che phụ đề gốc, chèn logo của bạn | Tool | — |
| 6 | **⏸ Duyệt khung hình** (ảnh trước/sau) | **Bạn** | Trang job (sửa vùng) / ảnh trên Telegram |
| 7 | **Gói CapCut**: phụ đề Việt, video đã che, nhạc nền / giọng đọc tuỳ chọn | Tool | Thư mục `<tên video>_capcut/` |
| 8 | **Tiêu đề & thumbnail**: 5 tiêu đề, mô tả, hashtag, chữ + prompt thumbnail, mô-típ, 8 khung hình đẹp | Tool | Trang job (nút Chép) và `<tên video>_capcut/goi_y/` |
| 9 | **⏸ Xuất trong CapCut**: kéo gói vào CapCut, làm giọng đọc, xuất | **Bạn** | CapCut Pro, xong bấm Duyệt để đóng job |

## 1. Danh sách job

![Danh sách job](anh/d01-danh-sach-job.png)

- Hàng trên cùng đếm job **đang chạy / chờ bạn duyệt / lỗi / trong hàng chờ**.
- **Khung vàng** gom các job đang dừng ở cổng duyệt. Bấm **Mở để duyệt →**.
- Thanh **Tiến trình** có mỗi đoạn là một bước: xanh lá = xong, cam = đang chờ duyệt, đỏ = lỗi.
- Job lỗi hiện luôn lý do, vd *Douyin cần cookie trình duyệt*. Mở job rồi bấm **Chạy lại từ bước dở** sau khi sửa.

## 2. Cổng 1 — Duyệt phụ đề

![Duyệt phụ đề](anh/d02-duyet-phu-de.png)

- 4 ô số liệu: số câu (có khớp bản gốc không), **lỗi** (trống, còn chữ Hán…), **cảnh báo** (đọc nhanh hơn 20 ký tự/giây, chồng giờ), **tên sai đã tự sửa** (theo `sua_ten.json` của bộ phim).
- **Câu cần xem**: câu gốc tiếng Trung đặt cạnh bản dịch, kèm lý do.
- Muốn sửa tay: mở file `.vi.srt` bằng **Sửa phụ đề** trong app Subtitle Translator, lưu lại, rồi quay lại đây bấm Duyệt.
- **Duyệt · chạy tiếp** cho quy trình đi tiếp. **Yêu cầu sửa (dịch lại)** quay về bước Dịch, kèm ghi chú của bạn.

## 3. Cổng 2 — Duyệt khung hình

![Duyệt khung hình](anh/d03-duyet-khung-hinh.png)

- **Khung hình xem thử**, có hai tab:
  - **Trước**: **khung đỏ** là logo cũ sẽ bị làm mờ, **khung cam** là dải che phụ đề gốc;
  - **Sau**: giống hệt video sẽ có.
- Dòng dưới ảnh tóm tắt: cách che phụ đề gốc, số vùng logo cũ, logo của bạn.
- Tập sau cùng **Bộ phim** dùng lại vùng đã duyệt (dòng *“Dùng mẫu đã lưu của bộ phim…”*). Thường chỉ cần bấm **Duyệt · xuất video**.

### Sửa vùng

![Sửa vùng che và logo](anh/d04-sua-vung.png)

- **Kéo khung** để di chuyển, **kéo chấm góc dưới phải** để đổi cỡ.
- **Phụ đề gốc**: chọn *Làm mờ / Xoá / Phủ hộp / Không che*, hoặc gõ số % cho vị trí bắt đầu và độ cao dải.
- **Vùng logo cũ**: bấm *Thêm vùng* rồi kéo tới logo. Logo chỉ xuất hiện một đoạn thì điền *Từ giây / Tới giây* (0 = hết video).
- **Logo của bạn**: đường dẫn file `.png` trên máy chạy dashboard, góc đặt, cỡ (% chiều ngang).
- Tick **Lưu làm mẫu cho bộ phim** để các tập sau dùng lại, rồi bấm **Lưu & tạo lại ảnh** (cuộn xuống cuối hộp thoại) để xem lại trước khi duyệt.

## 4. Cổng 3 — Xuất trong CapCut

Trước cổng này, thẻ **Tiêu đề & thumbnail YouTube** trên trang job có:
- 5 tiêu đề (mỗi cái có nút **Chép**), mô tả + hashtag (**Chép hết**), thể loại và mô-típ của tập;
- chữ trên thumbnail và **prompt tạo ảnh** (tiếng Anh): dán vào ChatGPT / Gemini kèm 1 thumbnail mẫu của kênh và 1 khung hình;
- 8 **khung hình đẹp** đã che phụ đề Trung + logo cũ, bấm để xem to.

Node này dùng nguồn AI đang bật trong vietsub_video. Muốn AI bắt chước cách đặt tên của kênh: ở trang Quy trình, mở node **Tiêu đề & thumbnail**, dán vài tiêu đề cũ vào ô *Tiêu đề cũ của kênh*.

![Job đã xong](anh/d07-job-xong.png)

- Sau bước **Gói CapCut**, khung *File* bên phải có dòng **Gói CapCut** và đường dẫn thư mục. Telegram cũng gửi đường dẫn này.
- Mở thư mục gói, làm theo `HUONG_DAN.txt` bên trong. Chi tiết có ảnh ở [vietsub_video/docs/HUONG_DAN_GOI_CAPCUT.md](https://github.com/DVSoai/vietsub_video/blob/main/docs/HUONG_DAN_GOI_CAPCUT.md):
  1. kéo `.capcut.mp4` vào CapCut;
  2. nhập phụ đề `.vi.srt`;
  3. chọn tất cả phụ đề → **Text to speech** → chọn giọng;
  4. kéo nhạc nền nếu có;
  5. Xuất.
- Xuất xong, quay lại dashboard bấm **Duyệt** để đóng job. **Yêu cầu sửa** sẽ tạo lại gói, vd sau khi bạn sửa vùng hoặc đổi tốc độ.

## 4b. Cắt bỏ đoạn không phải nội dung phim

Video có đoạn giới thiệu phim khác ở cuối (hoặc quảng cáo ở đầu): mở job → thẻ **Cắt bỏ đoạn** → nhập `10:25-hết` (bỏ từ 10:25 tới cuối), `0-0:05` (bỏ 5 giây đầu), nhiều đoạn cách nhau dấu phẩy → **Cắt**.
- Engine ra `<tên>_cat.mp4`, video gốc giữ nguyên; phụ đề gốc và phụ đề Việt tự dời giờ cho khớp.
- Đang chờ duyệt: ảnh xem thử tạo lại ngay. Job đã xong / lỗi / dừng: tự chạy lại từ bước **Dò logo** (ra gói CapCut mới, cần duyệt khung hình lại).
- Job đang chạy thì bấm **Dừng** trước. Chạy lại từ đầu vẫn dùng bản đã cắt.
- Bình luận trên job chỉ là ghi chú, không tự sửa gì.

## 4c. Nhắn AI sửa job

Trang job có ô **Nhắn AI sửa job này**: gõ yêu cầu bằng lời, Enter để gửi. Ví dụ:
- “Bỏ đoạn từ 10:25 tới hết, đó là giới thiệu phim khác”
- “Logo sang góc trên trái, nhỏ hơn chút” · “Dải che phụ đề gốc cao hơn một chút”
- “Câu 15 dịch lại cho tự nhiên hơn” · “Kỷ Bạch phải là Quý Bạch” (sửa cả tập và nhớ cho cả bộ phim)
- “Dịch lại cả tập, xưng hô huynh muội” · “Nhớ 季白 dịch là Quý Bạch cho cả bộ”

AI đọc phụ đề (gốc + dịch), cài đặt che / logo của job rồi **đề xuất** danh sách việc. Bấm **Làm** mới thực hiện, **Bỏ qua** nếu AI hiểu sai.
Đang chờ duyệt thì ảnh xem thử tạo lại ngay; job đã xong thì tự chạy lại bước cần thiết (xem thử / gói CapCut).
Cần key ở trang **Key AI**. AI không tự duyệt trừ khi bạn nói rõ “duyệt đi”.

## 5. Chỉnh quy trình (giọng đọc, tốc độ, bỏ bước)

![Quy trình Vietsub → Gói CapCut](anh/d05-quy-trinh-goi-capcut.png)

Trang **Quy trình** → mở **“Vietsub → Gói CapCut”**:

- **Kéo dây** từ chấm bên phải một node sang node khác để nối. Chọn node hoặc dây rồi bấm **Delete** để xoá.
- **Bảng bên trái**: thêm node. **Bấm vào một node** để mở cấu hình bên phải. Xong bấm **Lưu**.
- Tab **Lần chạy**: chọn một job để xem nó đã đi qua những node nào.

![Cấu hình node Gói CapCut](anh/d06-node-goi-capcut.png)

Node **Gói CapCut**:

| Ô | Dùng khi |
|---|---|
| **Tốc độ video** | Muốn giảm tốc (vd 0.8). Phụ đề, giọng VieNeu và nhạc nền tự giãn theo |
| **Xuất video đã che…** | Bỏ chọn nếu bạn tự che chữ gốc trong CapCut |
| **Nhạc nền bỏ giọng gốc** | Muốn có sẵn `nhac_nen.wav` (cần đã cài phần tách giọng trong app) |
| **Giọng đọc** | `capcut` = làm giọng bằng Text to speech của CapCut Pro (mặc định). `vieneu` = tool tạo sẵn `giong_viet.wav` |
| **Tốc độ giọng VieNeu (%)** | Chỉ dùng với `vieneu`, vd 120 |

Muốn dùng **cả hai cách giọng đọc** tuỳ phim: ở trang Quy trình bấm **Nhân bản**, đặt một bản `capcut` và một bản `vieneu`, rồi chọn bản phù hợp khi tạo job.

Node **Dò logo**: điền **đường dẫn logo `.png`** của bạn, góc, cỡ, và vị trí mặc định của dải phụ đề gốc. Bộ phim nào đã có mẫu thì node dùng mẫu, không dò lại.

## 6. Hook (Telegram, webhook)

![Hook](anh/d08-hook.png)

- Bật **Báo chờ duyệt** để Telegram gửi tin, kèm ảnh khi tới cổng *Duyệt khung hình*, với nút **✅ Duyệt / ✏ Sửa vùng**. Cần `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_IDS` trong `.env`, và Telegram ID của bạn ở trang **Người dùng**.
- **Gửi thử** để kiểm tra. **Lần gửi gần đây** cho biết tin nào đã gửi, tin nào lỗi.

## 6b. Trang Prompt dịch

Dặn AI cách dịch cho chuẩn hơn:
- **Prompt chung**: dùng cho mọi bộ phim. Bấm **Dùng mẫu tu tiên / huyền huyễn** để có sẵn quy tắc: phiên âm Hán Việt tên riêng, cảnh giới (Luyện Khí, Trúc Cơ, Kim Đan…), xưng hô sư tôn – đồ nhi, ta – ngươi… rồi sửa theo ý. Dòng bắt đầu bằng `#` là ghi chú, không gửi AI.
- **Theo bộ phim**: chọn bộ phim (đúng tên ô *Bộ phim* khi tạo job):
  - **Prompt riêng**: tên nhân vật chính, quan hệ, giọng điệu của phim.
  - **Bảng thuật ngữ**: tiếng Trung → tiếng Việt, AI luôn dịch đúng như vậy (vd 季白 → Quý Bạch).
  - **Bảng tên sai → đúng**: bước Kiểm tra tự sửa sau khi dịch (vd Kỷ Bạch → Quý Bạch).
- Lưu thành file trong thư mục bộ phim, mọi tập của bộ dùng chung; áp dụng từ lần dịch tới (job đã dịch xong: bấm **Yêu cầu sửa** ở cổng duyệt phụ đề để dịch lại).
- Ghi chú khi bấm **Yêu cầu sửa** ở cổng duyệt phụ đề cũng gửi cho AI lúc dịch lại.

## 7. Trang Key AI

Dịch phụ đề và gợi ý tiêu đề cần key AI. Không cần mở app Subtitle Translator nữa:
- Mỗi nhà có gói miễn phí (Groq, NVIDIA NIM, Cerebras, Gemini, OpenRouter, SiliconFlow, Zhipu) có nút **Lấy key miễn phí** và các bước làm.
- Copy key, dán vào ô **Thêm key**, bấm **Kiểm tra & lưu**. Engine tự đoán key của nhà nào, thử gọi AI một câu rồi mới lưu và bật.
- Mỗi nhà: bật/tắt, đổi model, xoá từng key, **Thử key**. Chỉ hiện 4 ký tự cuối của key.
- Có nhiều key / nhiều nhà thì engine xoay vòng, nhà nào hết lượt tự chuyển nhà khác.
- Job lỗi vì key thì trang job có link sang đây; thêm key xong bấm chạy lại job.
- Chỉ admin được thêm / sửa / xoá key; thành viên chỉ xem.
- Đang mở app Subtitle Translator thì tắt rồi mở lại app sau khi sửa key ở dashboard.

## 8. Trang Logo kênh

- Bấm **Tải logo lên** (PNG nền trong suốt là đẹp nhất, tối đa 5MB). Logo đầu tiên tự thành **logo mặc định**.
- **Logo mặc định cho mọi job**: chọn logo, vị trí (4 góc), cỡ (% chiều ngang), độ đậm. Khung bên trái xem trước vị trí.
- Job mới tự chèn logo mặc định ở bước **Dò logo**, nên ảnh “Sau” ở cổng duyệt khung hình đã có logo. Logo vào video đã che (gói CapCut) và video vietsub.
- Bộ phim đã có mẫu riêng (đã duyệt khung hình) thì dùng logo trong mẫu đó. Muốn đổi: mở job → **Sửa vùng** → ô **Logo của bạn**.
- Chỉ admin được tải lên / xoá / đổi mặc định.

## 9. Trang Cài đặt

Chỉ để xem, không sửa ở đây:
- **Engine**: Sẵn sàng / Lỗi, thư mục engine, nguồn AI, đã đăng nhập Bilibili chưa, ffmpeg.
- **Telegram**: bot đã chạy chưa, số chat được phép, webhook có ký HMAC không.
- **Đổi mật khẩu**: tài khoản admin đặt trong `.env` thì đổi `ADMIN_PASSWORD` ở `.env` rồi khởi động lại.

Bấm **Kiểm tra lại engine** sau khi đổi key AI trong app (thêm key ở trang **Key AI** thì không cần).
