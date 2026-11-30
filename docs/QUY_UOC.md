# Quy ước làm việc

Áp dụng cho mọi người (và AI) sửa repo này. Có chỗ chưa rõ thì làm theo cách code hiện có đang làm.

## 1. Ngôn ngữ

- Chữ người dùng thấy (giao diện, thông báo lỗi, log, tin Telegram), tài liệu, tên test và commit message: **tiếng Việt có dấu**.
- Tên biến, hàm, file, cột database, tên API và loại node: **tiếng Anh**, ví dụ `engine.translate` hay `gate.approve`.
- Comment trong code: tiếng Việt, ngắn gọn, giải thích *vì sao* chứ không kể lại code làm gì.

## 2. Nhánh và commit

- `main` luôn chạy được. Làm việc trên nhánh `feat/<tên>` hoặc `fix/<tên>`, xong thì mở PR vào `main`.
- Commit message tiếng Việt, câu đầu tóm tắt việc đã làm, ví dụ:
  ```
  Thêm node Lồng tiếng gọi app.cli dub

  - nodes.py: engine.dub (giọng theo series, tăng tốc tối đa 1.35x)
  - test: chạy qua cổng duyệt giọng với FakeEngine
  ```
- **Không** thêm dòng `Co-Authored-By` hay dòng ghi công AI.
- Không commit `.env`, `data/`, `web/dist/`, `web/node_modules/`, `.venv/` (đã có trong `.gitignore`).
- Trước khi commit phải chạy được: `pytest -q`, `npm run typecheck` và `npm run build`.

## 3. Backend (Python, `server/`)

- Python 3.11+. Dùng `from __future__ import annotations` và type hints cho hàm công khai.
- **Ranh giới engine**: chỉ gọi engine qua `Engine.run(cmd, args)`; không `import` gì từ repo `vietsub_video`. `args` luôn là list, không bao giờ ghép chuỗi lệnh shell.
- **API**:
  - Mọi route dưới `/api` phải có `Depends(current_user)`, hoặc `Depends(admin_user)` với việc sửa cấu hình, người dùng, xoá.
  - Lỗi trả về `HTTPException(status, "thông báo tiếng Việt")`. Giao diện hiện nguyên câu đó.
  - Request ghi (POST/PUT/PATCH/DELETE) bắt buộc có header `X-Requested-With: vietsub-admin`.
- **Database**: chỉ đi qua `Database` (`db.q / one / x / insert / update`). Câu SQL dùng tham số `?`, không ghép chuỗi giá trị vào SQL. Thêm cột mới thì dùng `ALTER TABLE` có kiểm tra, để database cũ của người dùng vẫn mở được.
- **Node mới**:
  1. viết `run(ctx) -> Result` trong `nodes.py`, rồi `register(NodeType(...))`;
  2. khai báo `params` (giao diện tự sinh form), `ports` và `retries`;
  3. ghi kết quả cần cho node sau vào `Result.vars`, đặt tên rõ ràng (`video`, `vi`, `report`, `out`…);
  4. thêm test dùng `FakeEngine` trong `tests/test_server.py`;
  5. ghi vào bảng node trong `docs/NODE.md` và README.
- **Mẫu chữ** `{job.id}` / `{vars.x}`: chỉ tra cứu bằng `render()`. Tuyệt đối không `eval` hay `format()` trên chuỗi do người dùng nhập.
- **Lỗi**:
  - `ValueError` nghĩa là sai dữ liệu: báo người dùng, không thử lại.
  - `EngineError` có mã 2, 3 hoặc 130 thì không thử lại.
  - Các mã còn lại thì thử lại theo `retries` của node.

## 4. Frontend (`web/`)

- React 19 + TypeScript strict. Không dùng `any`, cần thì dùng `unknown` rồi thu hẹp kiểu.
- **Thành phần giao diện**:
  - Dùng **shadcn/ui** trong `src/components/ui/`, thêm bằng `npx shadcn@latest add <tên>`.
  - Không tự viết lại nút, hộp thoại, select… khi shadcn đã có.
  - Phần dùng chung của app nằm ở `src/components/common.tsx`.
- **Style**: dùng class Tailwind, màu theo biến theme (`bg-primary`, `text-muted-foreground`…).
  - Màu trạng thái dùng `StatusBadge tone=…`, không tự đặt mã màu.
  - CSS riêng chỉ dành cho mặt phẳng node (`.fnode*` trong `styles.css`).
- **Icon**: `lucide-react`.
- **Gọi API**: chỉ qua `api.get/post/put/patch/del` trong `src/api.ts`. Thêm kiểu dữ liệu vào đó khi API đổi.
- **Thông báo**: thao tác xong thì `toast.success(...)`, lỗi thì `toast.error(e.message)` hoặc `ErrorAlert`. Hỏi xác nhận việc khó hoàn tác bằng `AlertDialog`.
- **Truy cập**:
  - nút thật là `<Button>`, link thật là `<Link>`;
  - nút chỉ có icon phải có `aria-label`;
  - ô nhập phải có nhãn (`Field` hoặc `Label`);
  - không đặt `onClick` lên `div`.
- **Chữ**: ngắn, nói rõ việc sẽ xảy ra, ví dụ “Duyệt · chạy tiếp”. Không viết chung chung kiểu “OK”.

## 5. Đặt tên file đầu ra (theo engine)

`tên.mp4` → `tên.zh.srt` → `tên.vi.srt` → `tên.vietsub.mp4`. Thư mục bộ phim chứa `thuat_ngu.json` (thuật ngữ) và `sua_ten.json` (tên sai → đúng).

Xuất video không bao giờ ghi đè: nếu file đã có, bản mới thêm hậu tố `-v2`, `-v3`…

## 6. Bảo mật — không được phá

- Không có đường nào chạy được job tới bước xuất video hoặc đăng **mà bỏ qua cổng duyệt** trong quy trình mẫu.
- Không thêm route mở không cần đăng nhập, trừ `/api/auth/state`, `/api/auth/login` và `/api/auth/setup` (chỉ dùng được khi chưa có ai).
- Không log mật khẩu, token, cookie hay key AI. Key AI nằm trong engine (DPAPI), dashboard không đọc.
- Bot Telegram chỉ tin **ID dạng số** trong allowlist. Nút duyệt phải gắn với một tài khoản dashboard.
- Mặc định chỉ nghe `127.0.0.1`. Mở ra mạng thì phải có HTTPS và `COOKIE_SECURE=1`.

## 7. Test

- Backend dùng `pytest` + `FastAPI TestClient` + `FakeEngine`. Không gọi mạng, không cần engine thật.
- `tests/test_engine_real.py` chỉ chạy lệnh `info` và một lệnh sai tham số với engine thật, không có engine thì tự bỏ qua.
- Tên test bằng tiếng Việt không dấu, mô tả hành vi, ví dụ `test_job_dung_o_cong_duyet_roi_xong`.
