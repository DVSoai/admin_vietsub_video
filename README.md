# Admin Vietsub — dashboard quản lý job vietsub

Bảng điều khiển chạy trên máy (local) cho kênh vietsub / lồng tiếng.

- **Job như issue GitHub**: mỗi phim / tập là một job, có nhãn, bình luận và lịch sử hoạt động.
- **Quy trình dạng node kiểu n8n**: kéo thả các bước tải, dịch, kiểm tra, cổng duyệt, xuất video; nối dây và rẽ nhánh.
- **Hook**: tự báo Telegram hoặc gọi webhook (vd sang n8n) khi có sự kiện.
- **Cổng duyệt bắt buộc**: không job nào tự xuất video hay đăng khi chưa có người bấm **Duyệt**.
- **Đăng nhập tài khoản**: phân quyền admin / thành viên.

Phần việc nặng (tải Bilibili, nghe giọng, dịch bằng AI, in phụ đề) do **engine** [vietsub_video](https://github.com/DVSoai/vietsub_video) làm, qua lệnh `python -m app.cli`. Dashboard chỉ điều phối các bước, không tự dịch hay xuất video.

```
Trình duyệt (React) ──HTTP──▶ Server Python (FastAPI + SQLite) ──tiến trình con──▶ vietsub_video: python -m app.cli …
                                    │  hàng chờ, bộ chạy quy trình, hook
Telegram ◀──── bot / thông báo ─────┘
```

**Hướng dẫn dùng có ảnh chụp từng màn hình: [docs/HUONG_DAN.md](docs/HUONG_DAN.md)**

![Danh sách job](docs/anh/d01-danh-sach-job.png)

---

## Mục lục

1. [Cần có gì](#1-cần-có-gì)
2. [Cài và chạy lần đầu](#2-cài-và-chạy-lần-đầu)
3. [Cấu hình `.env`](#3-cấu-hình-env)
4. [Dùng dashboard](#4-dùng-dashboard)
5. [Quy trình mẫu “Vietsub cơ bản”](#5-quy-trình-mẫu-vietsub-cơ-bản)
6. [Các loại node](#6-các-loại-node)
7. [Hook và Telegram](#7-hook-và-telegram)
8. [Tài khoản và bảo mật](#8-tài-khoản-và-bảo-mật)
9. [Phát triển](#9-phát-triển)
10. [Xử lý sự cố](#10-xử-lý-sự-cố)
11. [Lộ trình](#11-lộ-trình)

---

## 1. Cần có gì

| Thứ | Vì sao |
|---|---|
| Windows 10/11, **Python 3.11+** | chạy server dashboard |
| Repo **vietsub_video**, nhánh có `app/cli.py` (từ `feat/cli`) | engine làm tải / dịch / xuất. Chạy được `python main.py`. Key AI thêm ở trang **Key AI** của dashboard (hoặc trong app) |
| **Node.js LTS** (chỉ khi build giao diện) | build giao diện React một lần. Chạy dashboard thì không cần Node |
| (tuỳ chọn) Bot Telegram | tạo job bằng link và bấm duyệt từ điện thoại |

> Key AI, kiểu chữ phụ đề, che chữ cứng, logo… **vẫn chỉnh trong app Subtitle Translator**, lưu ở `vietsub_video/data/settings.json`. Dashboard dùng đúng cài đặt đó.
> Key được mã hoá bằng DPAPI, nên dashboard phải chạy **trên cùng tài khoản Windows** với app.

## 2. Cài và chạy lần đầu

```powershell
git clone https://github.com/DVSoai/admin_vietsub_video.git
cd admin_vietsub_video
copy .env.example .env        # rồi mở .env: điền ADMIN_PASSWORD, sửa ENGINE_DIR trỏ tới thư mục vietsub_video
run.bat
```

`run.bat` sẽ làm lần lượt:

1. Tạo môi trường `.venv` và cài thư viện server.
2. Build giao diện vào `web/dist`, nếu chưa có (cần Node.js).
3. Chạy server ở <http://127.0.0.1:8787>.

Mở trình duyệt vào địa chỉ đó và **đăng nhập bằng `ADMIN_USERNAME` / `ADMIN_PASSWORD` trong `.env`**. Sau đó vào **Cài đặt** và bấm **Kiểm tra lại engine**: phải thấy trạng thái *Sẵn sàng*, danh sách nguồn AI và ffmpeg.

> **Tài khoản admin hiện tạm đặt trong `.env`.**
> - Mỗi lần khởi động, server tạo tài khoản đó trong database, hoặc cập nhật nó cho khớp với `.env`.
> - Muốn đổi mật khẩu: sửa `ADMIN_PASSWORD` rồi khởi động lại. Mọi phiên đăng nhập cũ của tài khoản đó bị đăng xuất.
> - Trên giao diện, tài khoản này có nhãn **.env** và không đổi mật khẩu, hạ quyền hay xoá được.
> - Tài khoản thành viên khác vẫn tạo ở trang **Người dùng** và lưu trong database.
> - Sau này chuyển hẳn sang lưu tài khoản trên server: bỏ trống `ADMIN_USERNAME` và `ADMIN_PASSWORD`. Khi đó lần đầu mở web sẽ có trang **tạo tài khoản admin**.

Chạy tay, không dùng `run.bat`:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd web && npm install && npm run build && cd ..
.venv\Scripts\python -m server
```

## 3. Cấu hình `.env`

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | — | **tạm thời**: tài khoản admin đăng nhập dashboard (mật khẩu ≥ 8 ký tự, có chữ và số). Phải đặt cả hai hoặc bỏ trống cả hai |
| `ADMIN_DISPLAY_NAME` | = tên đăng nhập | tên hiển thị của admin |
| `ENGINE_DIR` | `..\vs\vietsub_video` | thư mục repo engine (có `app/cli.py`) |
| `ENGINE_PYTHON` | venv của engine (`ENGINE_DIR\.venv`, `\venv`) nếu có, không thì `python` trên PATH | python có đủ thư viện của engine, **không phải** `.venv` của dashboard |
| `MEDIA_DIR` | `%USERPROFILE%\Videos\vietsub_jobs` | nơi lưu video / phụ đề, mỗi **bộ phim** một thư mục con |
| `DATA_DIR` | `.\data` | database `dashboard.db` |
| `HOST`, `PORT` | `127.0.0.1`, `8787` | chỉ nghe trên máy này |
| `COOKIE_SECURE` | `0` | đặt `1` khi chạy sau HTTPS |
| `WORKERS` | `1` | số job chạy song song (máy một GPU thì để 1) |
| `MAX_EPISODES` | `100` | một link nhiều tập tạo tối đa bấy nhiêu job một lần |
| `TELEGRAM_BOT_TOKEN` | — | token bot từ @BotFather |
| `TELEGRAM_CHAT_IDS` | — | ID **dạng số** của các chat được phép, cách nhau bằng dấu phẩy |
| `WEBHOOK_SECRET` | — | khoá ký HMAC cho hook webhook |

## 4. Dùng dashboard

### Job
- Bấm **Job mới từ link** và điền:
  - **Link**: Bilibili / Douyin…
  - **Tên** và **Bộ phim**: các tập cùng bộ phim nằm chung một thư mục, nên dùng chung `thuat_ngu.json` (thuật ngữ) và `sua_ten.json` (tên sai → đúng).
  - **Tập**: link có nhiều tập (video nhiều phần P1, P2… hoặc tuyển tập 合集) thì **mỗi tập thành một job**, chạy lần lượt. Để trống = cả bộ; `1-10`, `1,3,5` = chỉ các tập đó; `này` = chỉ tập trong link. Bộ phim để trống thì lấy tên tuyển tập.
  - **Nhãn** và **ghi chú**.
- Job vào hàng chờ và chạy theo quy trình. Danh sách job hiện:
  - thanh tiến trình theo từng bước;
  - trạng thái: *Hàng chờ / Đang chạy / Chờ duyệt / Lỗi / Đã dừng / Xong / Đã đóng*;
  - khung vàng **“đang chờ bạn duyệt”** ở trên cùng.
- **Trang chi tiết job** gồm:
  - từng bước đã chạy, thời gian chạy, lỗi nếu có;
  - **thẻ cổng duyệt**: số câu, số lỗi, số cảnh báo, số tên đã tự sửa, và danh sách câu cần xem;
  - nhật ký chạy trực tiếp, hoạt động và bình luận;
  - các nút **Dừng**, **Chạy lại từ bước dở**, **Chạy lại từ đầu** (dùng lại file đã có), **Đóng job**, **Xoá** (chỉ admin; chỉ xoá trong dashboard, file trên máy vẫn giữ).
- Muốn sửa phụ đề bằng tay trước khi duyệt: mở file `.vi.srt` bằng **Sửa phụ đề** trong app Subtitle Translator, lưu lại, rồi bấm **Duyệt**.

### Quy trình (trình sửa node)
- **Thêm node**: bảng bên trái.
- **Nối dây**: kéo từ chấm bên phải của node (cổng ra) sang node khác. Node IF có hai cổng *đúng / sai*; cổng duyệt có hai cổng *Duyệt / Yêu cầu sửa*.
- **Xoá**: chọn node hoặc dây rồi bấm **Delete**.
- **Sửa node**: bấm vào node để mở bảng cấu hình bên phải (tham số, số lần thử lại khi lỗi).
- **Lưu**: server kiểm tra sơ đồ trước khi lưu, ví dụ cấm nối dây vào trigger, cấm cổng không tồn tại, bắt buộc có trigger.
- **Tab “Lần chạy”** (giống Executions của n8n): chọn một job để tô màu node đã chạy (✓ xong, ‖ chờ duyệt, ! lỗi) và dây đã đi qua. Bấm vào node để xem *dữ liệu ra*.

### Hook
Mỗi hook có dạng **khi sự kiện → làm việc**. Ví dụ `gate.waiting → gửi Telegram có nút Duyệt`, hay `job.done → gọi webhook n8n`.
- Có thể lọc theo nhãn job hoặc theo loại node.
- Có công tắc bật/tắt, nút **Gửi thử**, và bảng **lần gửi gần đây**.

### Nhắn AI sửa job
- Trang job có ô chat: gõ yêu cầu bằng lời (cắt đoạn, đổi logo, che phụ đề gốc, sửa câu, sửa tên, dịch lại…). `server/chat.py` gửi ngữ cảnh job qua `app.cli ask`, AI trả danh sách việc có cấu trúc; chỉ thực hiện khi người dùng bấm **Làm**.

### Prompt dịch
- Trang **Prompt dịch**: prompt chung (có mẫu tu tiên / huyền huyễn) + theo bộ phim: prompt riêng, bảng thuật ngữ (`thuat_ngu.json`), bảng tên sai (`sua_ten.json`) trong thư mục bộ phim. Node **Dịch** ghép prompt chung + bộ phim + ghi chú *Yêu cầu sửa* rồi gọi `translate --prompt <file>`.

### Logo kênh
- Trang **Logo kênh**: tải logo lên (lưu ở `DATA_DIR/logos`), đặt logo mặc định (vị trí, cỡ, độ đậm). Node **Dò logo** tự chèn logo mặc định cho job mới; mẫu của bộ phim hoặc tham số `logo_path` của node được ưu tiên hơn.

### Key AI
- Trang **Key AI**: link lấy key miễn phí của từng nhà, dán key là engine thử rồi lưu + bật; bật/tắt, đổi model, xoá, thử key. Key lưu trong `settings.json` của engine (mã hoá DPAPI), dashboard chỉ thấy 4 ký tự cuối.

## 5. Quy trình mẫu

Lần đầu chạy, dashboard tạo sẵn 2 quy trình:
- **“Vietsub → Gói CapCut”** (mặc định): bước cuối **bạn xuất trong CapCut Pro**. Tool không tự in phụ đề.
- **“Vietsub xuất MP4 tự động”**: tool tự in phụ đề và xuất `.vietsub.mp4`.

Hai quy trình giống nhau tới bước *Duyệt khung hình*:

```
Telegram Trigger ┐
Job mới ─────────┴─▶ Tải video ─▶ Dịch ─▶ Kiểm tra ─▶ IF còn lỗi? ──sai──▶ ⏸ Duyệt phụ đề
                                    ▲                    │đúng                │Duyệt            │Yêu cầu sửa → quay lại Dịch
                                    │                    ▼                    ▼
                                    │    IF dịch bù < 3 lần? ─đúng─▶ Dịch bù (fix) ─▶ (quay lại Kiểm tra)
                                    │                    │sai ─▶ ⏸ Duyệt phụ đề (kèm danh sách lỗi)
                                    │
           Dò logo ─▶ Xem thử khung hình ─▶ ⏸ Duyệt khung hình ──Duyệt──▶ Xuất video (lưu mẫu của bộ phim)
                              ▲                    │Sửa vùng / gửi lại
                              └────────────────────┘
Error Trigger ─▶ Báo lỗi Telegram
```

- **Kiểm tra** dùng `sua_ten.json` của bộ phim để tự sửa tên sai, ví dụ `Kỷ Bạch → Quý Bạch`, rồi đếm:
  - câu trống;
  - câu còn chữ Hán;
  - câu đọc nhanh hơn 20 ký tự/giây;
  - câu chồng giờ.
- File `<thư mục bộ phim>/sua_ten.json`:
  ```json
  {"fix": [{"wrong": "Kỷ Bạch", "right": "Quý Bạch"}, {"wrong": "đồ ăn vặt", "right": "linh thạch"}]}
  ```
- **Xuất video** không ghi đè bản cũ: nếu đã có `tên.vietsub.mp4`, bản mới thành `tên.vietsub-v2.mp4`.

### Bước cuối trong CapCut (quy trình mặc định)

Sau *Duyệt khung hình*:
1. Node **Gói CapCut** tạo thư mục `<tên video>_capcut/` (lệnh `app.cli capcut-pack` của engine), gồm:
   - `.vi.srt`: phụ đề Việt. Đặt **Tốc độ video** (vd 0.8) thì thời gian phụ đề tự giãn.
   - `.capcut.mp4`: video **đã che phụ đề gốc, làm mờ logo cũ, chèn logo của bạn, chưa in phụ đề Việt**.
   - `nhac_nen.wav` (tuỳ chọn): nhạc nền đã bỏ giọng gốc.
   - Giọng đọc: mặc định dùng **Text to speech của CapCut Pro**. Chọn `vieneu` thì có thêm `giong_viet.wav` tạo sẵn, tốc độ chỉnh được như 120%.
   - `HUONG_DAN.txt`: hướng dẫn từng bước.
2. Node **Tiêu đề & thumbnail** (`app.cli suggest`): AI đọc phụ đề Việt, gợi ý **5 tiêu đề, mô tả, hashtag, chữ trên thumbnail, prompt tạo ảnh thumbnail** và mô-típ của tập (sư tôn, sư tỷ, thánh nữ, nữ đế, hệ thống, giả heo ăn hổ…); chọn **8 khung hình đẹp đã che chữ gốc** làm nền thumbnail. Kết quả hiện trên trang job (có nút chép), file ở `<tên video>_capcut/goi_y/`. AI lỗi (hết key…) thì chỉ ghi log, job vẫn chạy tiếp.
3. **⏸ Xuất trong CapCut**: Telegram báo đường dẫn gói và tiêu đề gợi ý số 1. Bạn kéo vào CapCut, làm giọng đọc, chỉnh rồi xuất. Xong bấm **Duyệt** để đóng job; **Yêu cầu sửa** = tạo lại gói.

Tool **không sửa file dự án CapCut** và **không gọi API giọng đọc riêng của CapCut**, nên CapCut cập nhật không làm hỏng quy trình và tài khoản Pro không bị ảnh hưởng.

### Kiểm tra khung hình (che phụ đề gốc, làm mờ logo cũ, chèn logo của bạn)

1. **Dò logo**: lấy mẫu 36 khung hình rải đều cả video. Vùng nào **không đổi theo thời gian nhưng có nét** và nằm ở mép khung thì coi là logo / watermark / tiêu đề in sẵn.
   - Mặc định vùng đó sẽ được **làm mờ**.
   - Cùng lúc, node đặt **dải che phụ đề gốc** (mặc định làm mờ từ 82% chiều cao, cao 12%) và **logo của bạn** (cấu hình trong node *Dò logo*: đường dẫn file `.png`, góc, cỡ).
2. **Xem thử khung hình**: tạo 2 ảnh ở 25% và 60% thời lượng.
   - **Trước**: khung **đỏ** là logo cũ sẽ làm mờ, khung **cam** là dải che phụ đề gốc.
   - **Sau**: giống hệt video sẽ xuất (đã che, đã làm mờ, có phụ đề Việt và logo của bạn).
3. **⏸ Duyệt khung hình**: Telegram gửi các ảnh đó kèm nút **✅ Duyệt / ✏ Sửa vùng**.
   - Sai thì mở trang job, bấm **Sửa vùng**: kéo khung trên ảnh, thêm hoặc xoá vùng logo, đặt *từ giây / tới giây* cho logo chỉ xuất hiện một đoạn, chọn làm mờ / xoá / phủ hộp, đổi logo của bạn.
   - Bấm **Lưu & tạo lại ảnh**, rồi **Duyệt · xuất video**.
4. **Xuất video** xong thì vùng che, vùng logo và logo được lưu làm **mẫu của bộ phim**, khớp theo ô *Bộ phim* của job. Tập sau cùng bộ phim **dùng lại mẫu, không dò lại**, nhưng vẫn gửi ảnh để bạn duyệt, thường chỉ cần bấm Duyệt.

**Giới hạn:**
- Watermark **nhảy chỗ liên tục** (kiểu chống cắt logo) và logo nằm giữa khung thì bộ dò không bắt được. Hãy khoanh tay ở bước Sửa vùng, có đặt thời gian cho từng vùng.
- Vị trí phụ đề gốc lấy theo mẫu của bộ phim, hoặc theo mặc định của node; hệ thống chưa tự dò.

> Database tạo trước bản này vẫn giữ quy trình cũ. Server tự thêm quy trình **“Vietsub + kiểm tra khung hình”**; chọn nó khi tạo job, hoặc tắt quy trình cũ ở trang Quy trình.

## 6. Các loại node

| Nhóm | Node | Làm gì | Cổng ra |
|---|---|---|---|
| Trigger | Job mới, Telegram Trigger | điểm bắt đầu theo nguồn job | main |
| | Error Trigger | chạy khi một node bất kỳ lỗi | main |
| Engine | Tải video | `app.cli download` | main |
| | Dịch | `app.cli translate` (nghe giọng nếu chưa có `.zh.srt`; `mode=fix` chỉ dịch câu sót) | main |
| | Kiểm tra | `app.cli check --apply` → `vars.report` | main |
| | Dò logo | `app.cli detect-logo` (hoặc dùng mẫu của bộ phim) → `vars.render_overrides` | main |
| | Xem thử khung hình | `app.cli preview` → ảnh trước / sau (`vars.preview`) | main |
| | Gói CapCut | `app.cli capcut-pack` → thư mục kéo vào CapCut (`vars.capcut_dir`) → lưu mẫu bộ phim | main |
| | Tiêu đề & thumbnail | `app.cli suggest` → tiêu đề, mô tả, hashtag, prompt thumbnail, mô-típ, khung hình đẹp (`vars.suggest`, `vars.suggest_title`) | main |
| | Xuất video | `app.cli render --overrides` (kiểu chữ theo app; vùng che / logo theo job) → lưu mẫu bộ phim | main |
| Logic | IF | so một trường (`vars.report.errors > 0`, `job.labels contains hài`…) | đúng / sai |
| | Switch | rẽ theo giá trị (vd nhãn) | mỗi nhánh + “khác” |
| | Merge | gộp nhánh | main |
| Cổng duyệt | Cổng duyệt | dừng hẳn tới khi có người duyệt, không có hạn chờ; bật *Gửi kèm ảnh xem thử* để Telegram gửi ảnh trước/sau | Duyệt / Yêu cầu sửa |
| Thông báo | Telegram, Webhook | gửi tin, gọi URL | main |

Chi tiết tham số, dữ liệu mỗi node ghi vào `vars`, và cách thêm loại node mới: [docs/NODE.md](docs/NODE.md).

## 7. Hook và Telegram

1. Tạo bot bằng @BotFather, lấy token rồi điền vào `TELEGRAM_BOT_TOKEN`.
2. Lấy **ID dạng số** của bạn (nhắn @userinfobot) hoặc của nhóm, điền vào `TELEGRAM_CHAT_IDS`.
3. Khởi động lại dashboard. Trang Cài đặt phải hiện *Bot Telegram: Đang chạy*.
4. Vào **Người dùng** và điền **Telegram ID** cho từng tài khoản được phép **bấm Duyệt** trên Telegram.
5. Vào **Hook** và bật *Báo chờ duyệt*, *Báo job xong*.

Cách dùng: gửi cho bot một tin có link (kèm ghi chú nếu muốn), bot tạo job. Link nhiều tập thì mỗi tập một job; chỉ muốn vài tập thì viết kèm, vd `https://b23.tv/xxx tập 1-10 sư tôn` (phần còn lại là ghi chú). Khi job tới cổng duyệt, bot gửi tin có nút **✅ Duyệt / ✏ Yêu cầu sửa**. Lệnh `/jobs` liệt kê các job đang mở.

Webhook gửi `POST` JSON `{"event", "job", "node", …}`. Nếu đặt `WEBHOOK_SECRET`, request kèm header `X-Vietsub-Signature: sha256=<HMAC của body>`.

## 8. Tài khoản và bảo mật

- **Bắt buộc đăng nhập**, không có chế độ khách.
  - Hiện tại tài khoản admin khai trong `.env` (`ADMIN_USERNAME` / `ADMIN_PASSWORD`), mật khẩu vẫn được băm trước khi lưu vào database.
  - Nếu `.env` không khai, người đầu tiên mở dashboard tạo tài khoản admin; việc này chỉ làm được một lần.
- **Admin**: quy trình, hook, người dùng, xoá job.
- **Thành viên**: xem, tạo job, duyệt / yêu cầu sửa, bình luận, dừng / chạy lại job.
- **Mật khẩu**: băm bằng scrypt, cần ít nhất 8 ký tự, có cả chữ và số.
- **Phiên đăng nhập**: cookie `HttpOnly`, `SameSite=Strict`, hạn 7 ngày. Database chỉ lưu sha256 của token.
- **Chống dò mật khẩu**: sai 5 lần thì khoá 15 phút.
- **Chống CSRF**: mọi request ghi phải có header `X-Requested-With`.
- **Đổi hoặc đặt lại mật khẩu** thì phiên ở mọi nơi bị đăng xuất. Hệ thống luôn giữ ít nhất một admin đang hoạt động.
- **Telegram**: chỉ nhận tin từ chat có trong allowlist, xét theo ID số. Muốn duyệt bằng nút thì Telegram ID phải liên kết với một tài khoản dashboard.
- **Engine chạy bằng danh sách lệnh cố định** (`download / translate / check / render`). Tham số không đi qua shell. Tiêu đề và phụ đề video không bao giờ thành lệnh.
- **Mặc định chỉ nghe `127.0.0.1`.** Muốn truy cập từ máy khác, đặt dashboard sau reverse proxy HTTPS (Caddy, nginx…) và bật `COOKIE_SECURE=1`.
- **Không commit `.env` và `data/`** (đã có trong `.gitignore`).

## 9. Phát triển

Cấu trúc thư mục:

```
server/         FastAPI + SQLite (Python)
  main.py       API, đăng nhập, phục vụ web/dist
  auth.py       tài khoản, phiên, khoá khi sai nhiều
  workflow.py   kiểm tra sơ đồ + bộ chạy job theo dây nối
  nodes.py      các loại node (tham số, cổng ra, hàm chạy)
  engine.py     gọi vietsub_video qua CLI (JSON Lines) + FakeEngine cho test
  runner.py     hàng chờ job (luồng nền)
  hooks.py      hook Telegram / webhook (HMAC), lịch sử gửi
  bot.py        bot Telegram (tạo job, nút duyệt)
  seed.py       quy trình mẫu, hook mẫu
web/            React 19 + TypeScript + Vite + Tailwind CSS v4 + shadcn/ui + React Flow
  src/pages/    Jobs, Job, Workflows, WorkflowEditor, Hooks, Users, Settings
  src/components/ui/  thành phần shadcn (sinh bằng `npx shadcn add …`)
tests/          pytest (engine giả + một test nối engine thật nếu có)
docs/           quy ước, kiến trúc, node, giao thức engine
```

Chạy khi phát triển (hai cửa sổ):

```powershell
.venv\Scripts\python -m server          # API ở :8787
cd web; npm run dev                      # giao diện ở http://localhost:5173 (tự chuyển /api sang :8787)
```

Kiểm tra trước khi commit:

```powershell
.venv\Scripts\python -m pytest -q        # backend
cd web; npm run typecheck; npm run build # frontend
```

Quy ước code, đặt tên, commit: [docs/QUY_UOC.md](docs/QUY_UOC.md). Kiến trúc chi tiết: [docs/KIEN_TRUC.md](docs/KIEN_TRUC.md). Giao thức engine: [docs/ENGINE_CLI.md](docs/ENGINE_CLI.md).

## 10. Xử lý sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| Cài đặt → engine *Lỗi: Không thấy …/app/cli.py* | `ENGINE_DIR` sai, hoặc repo vietsub_video chưa ở nhánh có CLI (`git checkout feat/cli` hoặc nhánh `main` sau khi đã merge) |
| Server không chạy, báo *Tài khoản admin trong .env không hợp lệ* | `ADMIN_PASSWORD` quá ngắn hoặc chỉ toàn số / toàn chữ, hoặc mới đặt một trong hai biến `ADMIN_*` |
| Quên mật khẩu admin | sửa `ADMIN_PASSWORD` trong `.env` rồi khởi động lại |
| Engine lỗi *No module named …* | `ENGINE_PYTHON` đang trỏ tới python không có thư viện của engine. Trỏ tới python bạn dùng để chạy `python main.py` của vietsub_video |
| Job lỗi *Chưa nhập API key* (mã 3) | trang **Key AI** → lấy key miễn phí, dán vào **Thêm key**, rồi bấm **Chạy lại từ bước dở** |
| *Không giải mã được key* | dashboard đang chạy dưới tài khoản Windows khác với app. Chạy cùng tài khoản |
| Douyin lỗi khi tải | trong node **Tải video**, chọn *Cookie trình duyệt* = firefox / edge / chrome (trình duyệt đã đăng nhập Douyin) |
| Bilibili không lấy được phụ đề có sẵn | đăng nhập Bilibili trong app (tab Tìm & tải). Không có phụ đề thì bước Dịch tự nghe giọng |
| Trang trắng *Chưa build giao diện* | `cd web && npm install && npm run build` |
| Tắt dashboard giữa chừng | job đang chạy chuyển thành *Lỗi* khi mở lại. Bấm **Chạy lại từ bước dở** (file `.part` vẫn còn để tải tiếp) |

## 11. Lộ trình

- [ ] Node **Lồng tiếng** (VieNeu), cần thêm lệnh `dub` vào CLI của engine, kèm cổng duyệt giọng
- [ ] Node **Đăng YouTube (Riêng tư)**: project Google API phải qua audit thì mới chuyển video sang Công khai được
- [x] Dò logo, ảnh xem thử gửi Telegram, sửa vùng trên web, mẫu theo bộ phim
- [ ] Bắt watermark **nhảy chỗ** (dò chữ / bám mẫu theo từng khung hình) và tự dò vị trí phụ đề gốc
- [ ] Node **OCR** cho phim có chữ cứng mà không có phụ đề
- [ ] Đẩy cập nhật trực tiếp (SSE) thay cho việc tự tải lại mỗi 2–3 giây
- [ ] Xuất / nhập quy trình ra file JSON

---

Dashboard chỉ dùng cho nội dung bạn có quyền sử dụng. Khi đăng lại video, chủ kênh tự chịu trách nhiệm về bản quyền.
