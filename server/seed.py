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
        n("logo", "engine.detect_logo", "Dò logo", 1000, 300, cover_mode="blur", cover_y=85, cover_h=6, cover_x=15),
        n("prev", "engine.preview", "Xem thử khung hình", 1160, 300),
        n("gate2", "gate.approve", "Duyệt khung hình", 1320, 300, title="Duyệt khung hình", attach_preview=True,
          message="Job #{job.id} {job.title}: kiểm tra ảnh xem thử — khung đỏ là logo sẽ làm mờ, khung cam là dải che "
                  "phụ đề gốc. Sai thì bấm Sửa vùng rồi chỉnh trên dashboard."),
        n("render", "engine.render", "Xuất video", 1480, 300),
        n("errT", "trigger.error", "Error Trigger", 40, 470),
        n("errTg", "notify.telegram", "Báo lỗi Telegram", 200, 470,
          text="❌ Job #{job.id} {job.title} lỗi ở {error.node}: {error.message}"),
    ]
    e = lambda a, b, port="main": {"from": a, "port": port, "to": b}  # noqa: E731
    edges = [
        e("tg", "dl"), e("dash", "dl"), e("dl", "tr"), e("tr", "chk"), e("chk", "iferr"),
        e("iferr", "ifround", "true"), e("iferr", "gate1", "false"),
        e("ifround", "fix", "true"), e("ifround", "gate1", "false"), e("fix", "chk"),
        e("gate1", "logo", "approved"), e("gate1", "tr", "rejected"),
        e("logo", "prev"), e("prev", "gate2"),
        e("gate2", "render", "approved"), e("gate2", "prev", "rejected"),
        e("errT", "errTg"),
    ]
    notes = [{"id": "n1", "x": 1160, "y": 60, "w": 240,
              "text": "Cổng duyệt: job dừng hẳn tới khi bạn bấm Duyệt. “Yêu cầu sửa” quay về bước Dịch kèm ghi chú."},
             {"id": "n3", "x": 1160, "y": 470, "w": 300,
              "text": "Duyệt khung hình: Telegram gửi ảnh trước/sau. Sửa vùng trên trang job rồi bấm Tạo lại ảnh; duyệt xong "
                      "thì vùng che / logo được lưu làm mẫu của bộ phim cho tập sau."},
             {"id": "n2", "x": 360, "y": 470, "w": 260,
              "text": "Error Trigger chạy khi bất kỳ node nào lỗi. Cần TELEGRAM_BOT_TOKEN để gửi được."}]
    return {"nodes": nodes, "edges": edges, "notes": notes}


def vietsub_capcut() -> dict:
    """Như vietsub_basic nhưng bước cuối là Gói CapCut → Tiêu đề & thumbnail → người dùng xuất trong CapCut Pro."""
    g = vietsub_capcut_v3()
    for x in g["nodes"]:
        if x["id"] == "gate3":
            x["x"] = 1800
            x["params"]["message"] = (
                "Job #{job.id} {job.title}: gói CapCut ở {vars.capcut_dir} — mở HUONG_DAN.txt, kéo vào CapCut, làm giọng "
                "đọc rồi xuất. Tiêu đề gợi ý: {vars.suggest_title} (xem đủ tiêu đề, mô tả, hashtag, khung hình trên trang "
                "job). Xong bấm Duyệt để đóng job (Yêu cầu sửa = tạo lại gói).")
    g["nodes"].append({"id": "sug", "type": "engine.suggest", "name": "Tiêu đề & thumbnail", "x": 1640, "y": 300,
                       "params": {"frames": 8, "use_ai": True}})
    g["edges"] = [e for e in g["edges"] if not (e["from"] == "pack" and e["to"] == "gate3")] + [
        {"from": "pack", "port": "main", "to": "sug"}, {"from": "sug", "port": "main", "to": "gate3"}]
    return g


def vietsub_capcut_v3() -> dict:
    """Quy trình Gói CapCut bản seed v3 (chưa có Tiêu đề & thumbnail) — giữ để nhận ra quy trình chưa bị sửa tay."""
    g = vietsub_basic()
    g["nodes"] = [x for x in g["nodes"] if x["id"] != "render"] + [
        {"id": "pack", "type": "engine.capcut_pack", "name": "Gói CapCut", "x": 1480, "y": 300,
         "params": {"speed": 1.0, "make_video": True, "voice": "capcut"}},
        {"id": "gate3", "type": "gate.approve", "name": "Xuất trong CapCut", "x": 1640, "y": 300,
         "params": {"title": "Xuất trong CapCut",
                    "message": "Job #{job.id} {job.title}: gói CapCut ở {vars.capcut_dir} — mở HUONG_DAN.txt, kéo vào CapCut, "
                               "làm giọng đọc rồi xuất. Xong bấm Duyệt để đóng job (Yêu cầu sửa = tạo lại gói)."}},
    ]
    g["edges"] = [e for e in g["edges"] if e["to"] != "render"] + [
        {"from": "gate2", "port": "approved", "to": "pack"}, {"from": "pack", "port": "main", "to": "gate3"},
        {"from": "gate3", "port": "rejected", "to": "pack"},
    ]
    g["notes"] = [n for n in g["notes"] if n["id"] != "n3"] + [
        {"id": "n4", "x": 1320, "y": 470, "w": 320,
         "text": "Bước cuối làm trong CapCut Pro: Gói CapCut có phụ đề Việt (giãn theo tốc độ), video đã che chữ gốc + logo, "
                 "nhạc nền / giọng đọc tuỳ chọn. Giọng CapCut: chọn tất cả phụ đề → Text to speech."}]
    return g


def seed(db: Database, telegram_ready: bool):
    _seed_v1(db, telegram_ready)
    _seed_v2(db)
    _seed_v3(db)
    _seed_v4(db)
    _seed_v5(db)
    _seed_v6(db)
    _seed_v7(db)
    _seed_v8(db)


def _seed_v8(db: Database):
    """Thu gọn dải che mặc định cũ trong các workflow đã lưu."""
    if db.meta_get("seeded_v8") == "1":
        return
    import json

    for workflow in db.q("SELECT id, graph FROM workflows"):
        graph = workflow["graph"]
        if isinstance(graph, str):
            graph = json.loads(graph)
        changed = False
        for node in graph["nodes"]:
            params = node.get("params", {})
            if (node["type"] == "engine.detect_logo" and params.get("cover_mode") == "blur"
                    and params.get("cover_y") == 82 and params.get("cover_h") == 12 and "cover_x" not in params):
                params.update(cover_y=85, cover_h=6, cover_x=15)
                changed = True
        if changed:
            db.update("workflows", workflow["id"], graph=graph, updated_at=time.time())
    db.meta_set("seeded_v8", "1")


def _seed_v7(db: Database):
    if db.meta_get("seeded_v7") == "1":
        return
    import json

    for workflow in db.q("SELECT id, graph FROM workflows WHERE name=?", ("Vietsub → MP4 có giọng Việt",)):
        graph = workflow["graph"]
        if isinstance(graph, str):
            graph = json.loads(graph)
        for node in graph["nodes"]:
            if node["id"] == "dub" and node["type"] == "engine.dub" and node["params"].get("original_volume") == 15:
                node["params"]["original_volume"] = 0
                db.update("workflows", workflow["id"], graph=graph, updated_at=time.time())
                break
    db.meta_set("seeded_v7", "1")


def _seed_v6(db: Database):
    if db.meta_get("seeded_v6") == "1":
        return
    import json

    for workflow in db.q("SELECT id, graph FROM workflows WHERE name=?", ("Vietsub → MP4 có giọng Việt",)):
        graph = workflow["graph"]
        if isinstance(graph, str):
            graph = json.loads(graph)
        render = next((n for n in graph["nodes"] if n["id"] == "render" and n["type"] == "engine.render"), None)
        if not render or any(n["id"] == "social-clip" for n in graph["nodes"]):
            continue
        if any(edge["from"] == "render" for edge in graph["edges"]):
            continue
        graph["nodes"].append({"id": "social-clip", "type": "engine.social_clip", "name": "Tạo clip TikTok",
                               "x": render["x"] + 160, "y": render["y"], "params": {"enabled": False, "length": 600}})
        graph["edges"].append({"from": "render", "port": "main", "to": "social-clip"})
        db.update("workflows", workflow["id"], graph=graph, updated_at=time.time())
    db.meta_set("seeded_v6", "1")


def _seed_v5(db: Database):
    if db.meta_get("seeded_v5") == "1":
        return
    import json
    graph = vietsub_basic()
    for edge in graph["edges"]:
        if edge["to"] == "render":
            edge["to"] = "dub"
    for node in graph["nodes"]:
        if node["id"] == "render":
            node["x"] += 160
    graph["nodes"].append({"id": "dub", "type": "engine.dub", "name": "Giọng Việt online",
                           "x": 1480, "y": 300, "params": {"voice": "vi-VN-HoaiMyNeural", "rate": 12,
                                                          "original_volume": 0}})
    graph["edges"].append({"from": "dub", "port": "main", "to": "render"})
    now = time.time()
    db.insert("workflows", name="Vietsub → MP4 có giọng Việt",
              description="Dịch và duyệt phụ đề, tạo giọng Việt online, bỏ tiếng gốc rồi xuất MP4.",
              graph=json.dumps(graph, ensure_ascii=False), active=1, created_at=now, updated_at=now)
    db.meta_set("seeded_v5", "1")


def _seed_v4(db: Database):
    """Chèn node Tiêu đề & thumbnail vào quy trình “Vietsub → Gói CapCut” nếu người dùng chưa sửa tay quy trình đó."""
    if db.meta_get("seeded_v4") == "1":
        return
    import json
    old = vietsub_capcut_v3()
    for w in db.q("SELECT id, graph FROM workflows"):
        g = w["graph"] if isinstance(w["graph"], dict) else json.loads(w["graph"])
        if g == old:
            db.update("workflows", w["id"], graph=vietsub_capcut(), updated_at=time.time())
    db.meta_set("seeded_v4", "1")


def _seed_v3(db: Database):
    """Thêm quy trình kết thúc bằng Gói CapCut cho database cũ (không sửa quy trình đang có)."""
    if db.meta_get("seeded_v3") == "1":
        return
    import json
    has = any("engine.capcut_pack" in json.dumps(w["graph"]) for w in db.q("SELECT graph FROM workflows"))
    if not has:
        now = time.time()
        db.insert("workflows", name="Vietsub → Gói CapCut",
                  description="Tải → dịch → duyệt phụ đề → dò logo → duyệt khung hình → Gói CapCut → bạn xuất trong CapCut",
                  graph=json.dumps(vietsub_capcut(), ensure_ascii=False), active=1, created_at=now, updated_at=now)
    db.meta_set("seeded_v3", "1")


def _seed_v2(db: Database):
    """Database tạo trước khi có bước kiểm tra khung hình: thêm quy trình mới (không sửa quy trình cũ của người dùng)."""
    if db.meta_get("seeded_v2") == "1":
        return
    import json
    has = any("engine.preview" in json.dumps(w["graph"]) for w in db.q("SELECT graph FROM workflows"))
    if not has:
        now = time.time()
        db.insert("workflows", name="Vietsub + kiểm tra khung hình",
                  description="Như Vietsub cơ bản, thêm dò logo, ảnh xem thử gửi Telegram và duyệt khung hình trước khi xuất",
                  graph=json.dumps(vietsub_basic(), ensure_ascii=False), active=1, created_at=now, updated_at=now)
    db.meta_set("seeded_v2", "1")


def _seed_v1(db: Database, telegram_ready: bool):
    if db.meta_get("seeded") == "1":
        return
    now = time.time()
    if not db.one("SELECT id FROM workflows LIMIT 1"):
        import json
        db.insert("workflows", name="Vietsub → Gói CapCut",
                  description="Tải → dịch → kiểm tra (dịch bù tối đa 2 lần) → duyệt phụ đề → dò logo → duyệt khung hình "
                              "→ Gói CapCut → bạn xuất trong CapCut Pro",
                  graph=json.dumps(vietsub_capcut(), ensure_ascii=False), active=1, created_at=now, updated_at=now)
        db.insert("workflows", name="Vietsub xuất MP4 tự động",
                  description="Như trên nhưng tool tự in phụ đề và xuất .vietsub.mp4 (không qua CapCut)",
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
