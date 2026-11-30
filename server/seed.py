"""Dữ liệu mẫu khi chạy lần đầu: quy trình "Vietsub cơ bản" và vài hook (tắt sẵn nếu chưa cài Telegram)."""
from __future__ import annotations

import time

from .db import Database


def vietsub_basic() -> dict:
    n = lambda id_, type_, name, x, y, **params: {"id": id_, "type": type_, "name": name, "x": x, "y": y, "params": params}  # noqa: E731
    nodes = [
        n("tg", "trigger.telegram", "Telegram Trigger", 40, 90),
        n("dash", "trigger.manual", "Job mới", 40, 250),
        n("dl", "engine.download", "Tải video", 200, 170, quality="Cao nhất có thể", subs=True),
        n("tr", "engine.translate", "Dịch", 360, 170, batch=50),
        n("chk", "engine.check", "Kiểm tra", 520, 170, fix_names="auto", apply=True),
        n("iferr", "logic.if", "Còn lỗi?", 680, 170, field="vars.report.errors", op=">", value="0"),
        n("ifround", "logic.if", "Dịch bù < 3 lần?", 840, 60, field="vars.check_rounds", op="<", value="3"),
        n("fix", "engine.translate", "Dịch bù", 1000, 60, mode="fix"),
        n("gate1", "gate.approve", "Duyệt phụ đề", 840, 300, title="Duyệt phụ đề",
          message="Job #{job.id} {job.title}: {vars.cues} câu, {vars.report.errors} lỗi, {vars.report.warnings} cảnh báo, "
                  "đã tự sửa {vars.report.names_fixed} tên."),
        n("render", "engine.render", "Xuất video", 1000, 300),
        n("errT", "trigger.error", "Error Trigger", 40, 470),
        n("errTg", "notify.telegram", "Báo lỗi Telegram", 200, 470,
          text="❌ Job #{job.id} {job.title} lỗi ở {error.node}: {error.message}"),
    ]
    e = lambda a, b, port="main": {"from": a, "port": port, "to": b}  # noqa: E731
    edges = [
        e("tg", "dl"), e("dash", "dl"), e("dl", "tr"), e("tr", "chk"), e("chk", "iferr"),
        e("iferr", "ifround", "true"), e("iferr", "gate1", "false"),
        e("ifround", "fix", "true"), e("ifround", "gate1", "false"), e("fix", "chk"),
        e("gate1", "render", "approved"), e("gate1", "tr", "rejected"),
        e("errT", "errTg"),
    ]
    notes = [{"id": "n1", "x": 1160, "y": 60, "w": 240,
              "text": "Cổng duyệt: job dừng hẳn tới khi bạn bấm Duyệt. “Yêu cầu sửa” quay về bước Dịch kèm ghi chú."},
             {"id": "n2", "x": 360, "y": 470, "w": 260,
              "text": "Error Trigger chạy khi bất kỳ node nào lỗi. Cần TELEGRAM_BOT_TOKEN để gửi được."}]
    return {"nodes": nodes, "edges": edges, "notes": notes}


def seed(db: Database, telegram_ready: bool):
    if db.meta_get("seeded") == "1":
        return
    now = time.time()
    if not db.one("SELECT id FROM workflows LIMIT 1"):
        import json
        db.insert("workflows", name="Vietsub cơ bản",
                  description="Tải → dịch → kiểm tra (dịch bù tối đa 2 lần) → duyệt phụ đề → xuất video vietsub",
                  graph=json.dumps(vietsub_basic(), ensure_ascii=False), active=1, created_at=now, updated_at=now)
    if not db.one("SELECT id FROM hooks LIMIT 1"):
        on = 1 if telegram_ready else 0
        db.insert("hooks", name="Báo chờ duyệt", event="gate.waiting", match={}, action="telegram",
                  config={"buttons": True}, enabled=on, created_at=now)
        db.insert("hooks", name="Báo job xong", event="job.done", match={}, action="telegram", config={},
                  enabled=on, created_at=now)
        db.insert("hooks", name="Gọi n8n khi xong (mẫu)", event="job.done", match={}, action="webhook",
                  config={"url": "http://localhost:5678/webhook/vietsub-done"}, enabled=0, created_at=now)
    db.meta_set("seeded", "1")
