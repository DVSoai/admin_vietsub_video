# Giao thức engine (tóm tắt)

Bản gốc nằm ở repo engine: `vietsub_video/docs/CLI.md`. Hai bản phải khớp nhau. Dashboard hiện hỗ trợ **protocol 1** (`SUPPORTED_PROTOCOL` trong `server/engine.py`).

## Gọi

```
<ENGINE_PYTHON> -m app.cli --stop-file <file> <lệnh> [tham số...]      (cwd = ENGINE_DIR)
```

| Lệnh | Dashboard dùng ở node | Kết quả `data` |
|---|---|---|
| `info` | trang Cài đặt | `protocol`, `providers[]`, `bili_login`, `ffmpeg`, `source_lang`, `target_lang`… |
| `cut <video> --remove "10:25-hết" [--srt F]…` | job → Cắt bỏ đoạn | `video`, `subs{cũ: mới}`, `removed`, `duration`, `new_duration` |
| `ask --system-file S --user-file U` | job → Nhắn AI sửa | `text`, `provider` |
| `ai-keys` | trang Key AI | `providers[{name, free, signup, note, enabled, model, models[], keys[{n, tail}], in_use}]`, `in_use[]`, `problem` |
| `ai-key-add <key> [--provider auto\|TÊN] [--no-check]` | trang Key AI (Thêm key) | `provider`, `check`, `entry`, `state` |
| `ai-key-set <nhà> [--enable\|--disable] [--model M] [--remove N]… [--remove-all]` | trang Key AI (bật/tắt, model, xoá) | `entry`, `state` |
| `ai-key-test [nhà]` | trang Key AI (Thử key) | `results[{provider, n, tail, ok, msg}]`, `ok`, `total` |
| `download <link> --out DIR [--quality Q] [--no-subs] [--cookies B]` | `engine.download` | `video`, `title`, `site`, `subs[]` |
| `translate <video\|.srt> [--mode translate\|fix] [--batch N] …` | `engine.translate` | `src`, `vi`, `cues`, `untranslated[]` |
| `check <vi.srt> [--src zh.srt] [--fix-names auto] [--apply]` | `engine.check` | `cues`, `errors`, `warnings`, `items[]`, `names_fixed[]` |
| `render <video> <vi.srt> --out FILE [--audio F] [--overwrite]` | `engine.render` | `out`, `size_mb` |

## Đầu ra

- **stdout** chỉ có JSON Lines, mỗi dòng có `type`: `start`, `log`, `progress`, `event`, `result`, `error`.
- Dashboard xử lý như sau:
  - `log` ghi vào bảng `logs` của job;
  - `progress.pct` ghi vào `jobs.progress`;
  - `result.data` thành kết quả của node;
  - `error` thành `EngineError`.
- Engine chạy tiếp được dù gặp dòng không phải JSON hoặc `type` lạ (bỏ qua chúng).
- **stderr**: dashboard giữ 40 dòng cuối, kèm vào thông báo lỗi khi engine thoát mà không in dòng `error`.

## Mã thoát

| Mã | Nghĩa | Dashboard |
|---|---|---|
| 0 | xong | đi tiếp |
| 1 | lỗi khi chạy | thử lại theo `retries` của node |
| 2 | sai tham số, thiếu file, file đích đã có | lỗi, không thử lại |
| 3 | thiếu cấu hình (chưa có key AI…) | lỗi, không thử lại, báo mở app để cài |
| 130 | bị dừng | job sang `stopped` |

## Dừng

Dashboard tạo file `--stop-file`. Engine thấy file thì tự dừng trong khoảng 1 giây và thoát 130. Sau 30 giây mà engine chưa thoát thì dashboard kill tiến trình.

## Đổi giao thức

Thêm trường hay thêm lệnh mới: giữ nguyên `protocol`, dashboard cũ bỏ qua trường lạ. Đổi nghĩa trường cũ hay mã thoát: tăng `PROTOCOL` ở engine, cập nhật `SUPPORTED_PROTOCOL` và file này.
