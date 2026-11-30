# Các loại node

Mỗi node đọc và ghi `job.vars`, là dữ liệu dùng chung giữa các node của một job. Trong mẫu chữ (tin Telegram, lời nhắn cổng duyệt) và trong ô *Trường* của IF/Switch, dùng đường dẫn như `job.title`, `job.labels`, `vars.report.errors`, `error.message`.

## Trigger

| Loại | Khi nào | Ghi vào `vars` |
|---|---|---|
| `trigger.manual` — Job mới | job tạo từ dashboard hoặc API | — |
| `trigger.telegram` — Telegram Trigger | job tạo từ tin nhắn có link gửi bot | — |
| `trigger.error` — Error Trigger | một node bất kỳ lỗi (chạy sau khi job đã sang `failed`) | — · dùng `{error.node}`, `{error.message}` |

## Engine (gọi `python -m app.cli`)

| Loại | Lệnh | Tham số | Ghi vào `vars` | Thử lại mặc định |
|---|---|---|---|---|
| `engine.download` — Tải video | `download <link> --out <thư mục phim>` | chất lượng, tải phụ đề có sẵn, cookie trình duyệt, thư mục lưu | `video`, `title`, `film_dir`, `subs[]`, `has_zh` | 2 |
| `engine.translate` — Dịch | `translate <video> --mode translate\|fix` | chế độ, câu mỗi lô, số luồng, giới hạn rpm, prompt, nghe giọng, chỉ nghe giọng | `src`, `vi`, `cues`, `untranslated` | 1 |
| `engine.check` — Kiểm tra | `check <vi> --src <zh> --fix-names auto --apply` | bảng tên sai, tự sửa vào file, số câu liệt kê | `report{cues, src_cues, count_match, errors, warnings, names_fixed, items[]}`, `check_rounds` | 0 |
| `engine.detect_logo` — Dò logo | `detect-logo <video>` (bỏ qua nếu có mẫu bộ phim) | dùng mẫu bộ phim, dò lại, cách xử lý logo cũ (blur/erase/box), che phụ đề gốc + vị trí, file logo của bạn + góc + cỡ | `render_overrides{cover, regions[], logo}`, `logo_detect{from_preset, found, note}` | 1 |
| `engine.preview` — Xem thử khung hình | `preview <video> --sub <vi> --overrides <file> --out <thư mục job>` | chụp ở giây | `preview{frames[{at, raw, before, after}], width, height}`, `preview_rev` | 1 |
| `engine.suggest` — Tiêu đề & thumbnail | `suggest <vi> --out <gói>/goi_y [--video V --frames N --overrides F \| --no-frames] [--no-ai] [--examples a\|b] [--note]` | số khung hình, dùng AI, tiêu đề cũ của kênh, ghi chú, lỗi thì dừng job (mặc định không), thư mục | `suggest`, `suggest_title`, `suggest_rev` | 1 |
| `engine.capcut_pack` — Gói CapCut | `capcut-pack <video> <vi> --out <tên>_capcut --speed S [--no-video] [--overrides] [--bgm] [--voice auto --voice-speed]` | tốc độ video, xuất video đã che, nhạc nền, giọng (`capcut` = Text to speech trong CapCut / `vieneu`), id giọng VieNeu, tốc độ giọng %, thư mục, lưu mẫu bộ phim | `capcut_dir`, `capcut_files` (và lưu `series_presets`) | 1 |
| `engine.render` — Xuất video | `render <video> <vi> --out <file> [--overrides <file>]` | file ra, ghi đè, lưu làm mẫu bộ phim | `out` (và lưu `series_presets`) | 1 |

- File của dashboard cho từng job (overrides.json, ảnh xem thử) nằm ở `<thư mục phim>/.vietsub_admin/job-<id>/`.
- Thư mục phim mặc định là `MEDIA_DIR/<Bộ phim>`, hoặc `MEDIA_DIR/job-<id>` nếu job không ghi bộ phim.
- Xuất video không bao giờ ghi đè, trừ khi bật *Ghi đè*: nếu file đã có, bản mới thêm hậu tố `-v2`, `-v3`…

## Logic

| Loại | Tham số | Cổng ra |
|---|---|---|
| `logic.if` | `field` (vd `vars.report.errors`), `op` (`exists`, `not_exists`, `==`, `!=`, `>`, `>=`, `<`, `<=`, `contains`, `not_contains`), `value` | `true`, `false` |
| `logic.switch` | `field` (mặc định `job.labels`), `cases` cách nhau dấu phẩy | mỗi nhánh trong `cases` + `khác` |
| `logic.merge` | — | `main` |

- `contains` với một danh sách (vd `job.labels`) so khớp nguyên phần tử, không phân biệt hoa thường. Với chuỗi thì tìm chuỗi con.
- So sánh số tự đổi `"3"` thành `3`.

## Cổng duyệt

| Loại | Tham số | Cổng ra |
|---|---|---|
| `gate.approve` | `title`, `message` (mẫu chữ gửi kèm Telegram), `attach_preview` (gửi kèm ảnh trước/sau của `vars.preview`) | `approved`, `rejected` |

- Lần đầu chạy tới, node phát sự kiện `gate.waiting` (hook Telegram gửi kèm nút) và dừng job.
- Khi người duyệt bấm:
  - **Duyệt**: đi theo cổng `approved`.
  - **Yêu cầu sửa**: đi theo cổng `rejected`, ghi chú được lưu vào `vars.revise_note`.

## Thông báo

| Loại | Tham số | Ghi chú |
|---|---|---|
| `notify.telegram` | `text` (mẫu chữ) | gửi cho mọi chat trong `TELEGRAM_CHAT_IDS` |
| `notify.webhook` | `url` (mẫu chữ) | POST `{job, vars, node}`, ký HMAC nếu có `WEBHOOK_SECRET` |

## Thêm loại node mới

Ví dụ thêm một node dọn file tạm:

```python
# server/nodes.py
def run_cleanup(ctx) -> Result:
    folder = ctx.vars.get("film_dir")
    if not folder:
        raise ValueError("Chưa có thư mục phim")          # ValueError: báo người dùng, không thử lại
    removed = ...                                          # làm việc
    ctx.log(f"Đã xoá {removed} file tạm")
    return Result(output={"removed": removed})

register(NodeType("util.cleanup", "Dọn file tạm", "logic", run_cleanup, params=[
    Param("pattern", "Mẫu file", "text", "*.part"),
], help="Xoá file tạm trong thư mục phim"))
```

Giao diện tự hiện node mới trong bảng *Thêm node* và tự sinh form cấu hình từ `params`. Nhớ thêm test trong `tests/test_server.py` và cập nhật file này.
