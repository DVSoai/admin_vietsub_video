# Kiến trúc

## Tổng thể

```
┌───────────────┐   HTTP (cookie phiên)   ┌──────────────────────────── server (Python) ───────────────────────────┐
│ Trình duyệt   │ ──────────────────────▶ │ FastAPI (main.py) ── Auth (auth.py)                                     │
│ React + RF    │ ◀────────────────────── │   │                                                                    │
└───────────────┘   JSON, tự tải lại 2-3s │   ├─ Database SQLite (db.py): jobs, node_runs, logs, events, workflows, │
                                          │   │                      hooks, hook_deliveries, users, sessions       │
┌───────────────┐   long-poll / sendMessage│   ├─ Runner (runner.py): luồng nền lấy job 'queued'                    │
│ Telegram      │ ◀──────────────────────▶ │   │     └─ Executor (workflow.py): đi theo sơ đồ node                  │
└───────────────┘        bot.py           │   │            └─ Node (nodes.py) ── Engine.run (engine.py) ──┐        │
                                          │   └─ Notifier (hooks.py): Telegram / webhook (HMAC)          │        │
┌───────────────┐   POST JSON có ký       │                                                               │        │
│ n8n / dịch vụ │ ◀────────────────────── │                                                               │        │
└───────────────┘                         └───────────────────────────────────────────────────────────────┼────────┘
                                                                                                          │ tiến trình con
                                          ┌──────────────── vietsub_video (engine) ────────────────┐      │
                                          │ python -m app.cli download | translate | check | render │ ◀────┘
                                          │ stdout: JSON Lines · mã thoát 0/1/2/3/130 · --stop-file  │
                                          └─────────────────────────────────────────────────────────┘
```

## Vòng đời một job

| Trạng thái | Nghĩa | Chuyển sang |
|---|---|---|
| `queued` | chờ Runner lấy | `running` |
| `running` | Executor đang chạy node | `waiting` (gặp cổng duyệt), `failed`, `stopped`, `done` |
| `waiting` | dừng ở cổng duyệt, không có hạn chờ | `queued` sau khi Duyệt / Yêu cầu sửa |
| `failed` | một node lỗi (đã thử lại theo `retries`) | `queued` khi bấm Chạy lại (tiếp từ node lỗi) |
| `stopped` | người dùng bấm Dừng (engine nhận `--stop-file` rồi thoát 130) | `queued` khi bấm Chạy lại |
| `done` | đi hết sơ đồ | `queued` khi bấm Chạy lại từ đầu |
| `cancelled` | người dùng đóng job | — |

- `jobs.cursor` lưu danh sách node đang chờ chạy, nhờ đó job chạy tiếp được sau cổng duyệt, sau khi lỗi, hay sau khi dashboard khởi động lại.
- `jobs.vars` là dữ liệu chung của job: node trước ghi vào (`video`, `src`, `vi`, `report`, `out`…), node sau đọc ra.

## Chạy theo sơ đồ (Executor)

1. Chọn trigger hợp với `job.source`: `trigger.telegram` cho job đến từ Telegram, `trigger.manual` cho job còn lại.
2. Lấy node đầu hàng đợi, gọi `NodeType.run(ctx)`. Kết quả trả về là `Result(port, output, vars, wait)`.
3. Ghi một dòng `node_runs` (trạng thái, cổng ra, dữ liệu ra, lỗi, lần thử) rồi gộp `vars` vào job.
4. Theo các dây `edges` đi ra từ đúng `port`, đưa node đích lên đầu hàng đợi (đi sâu theo nhánh trước).
5. `wait=True`: lưu `cursor`, job sang `waiting` rồi thoát. Khi có quyết định, `cursor[0].decision` được ghi lại và cổng duyệt trả `approved` hoặc `rejected`.
6. Node lỗi:
   - thử lại theo `retries`, trừ `ValueError` và `EngineError` mã 2, 3, 130;
   - hết lượt thử thì job sang `failed`, phát hook `step.failed` và `job.failed`;
   - chạy nhánh `trigger.error`.
7. Một node chạy quá `MAX_VISITS` lần trong một lượt thì coi là vòng lặp vô tận và báo lỗi.

## Engine

Mỗi node engine chạy **một tiến trình con riêng**: engine lỗi, treo hay hết bộ nhớ GPU thì chỉ job đó lỗi, dashboard vẫn sống.

- Engine đọc cài đặt AI, kiểu chữ, che chữ… từ `vietsub_video/data/settings.json`, tức là đúng cài đặt của app Subtitle Translator.
- Dừng êm: dashboard tạo file `--stop-file`, engine thấy file thì dừng trong khoảng 1 giây (chờ request AI đang chạy xong).

Chi tiết giao thức: [ENGINE_CLI.md](ENGINE_CLI.md).

## Đăng nhập

- `users`: mật khẩu băm bằng scrypt, vai trò `admin` hoặc `member`, `telegram_id` để duyệt từ Telegram.
- `sessions`: lưu sha256 của token trong cookie, hạn 7 ngày. Đổi mật khẩu hoặc khoá tài khoản thì xoá mọi phiên của người đó.
- `login_attempts`: sai 5 lần trong 15 phút thì khoá. Khoá theo cặp *tên đăng nhập + IP*.

## Giao diện

- HashRouter (`/#/jobs`, `/#/jobs/12`, `/#/workflows/1?job=12`…), nên server chỉ cần trả `index.html`.
- Dữ liệu tự tải lại bằng `usePoll` (2,5–5 giây, dừng khi tab trình duyệt bị ẩn). Log của job đang chạy đọc nối tiếp bằng `?after=<id cuối>`.
- Trình sửa node dùng React Flow. Sơ đồ lưu dạng `{nodes, edges, notes}` (xem `server/workflow.py`), nên giao diện chỉ việc chuyển qua lại giữa node của React Flow và dạng lưu.
