"""Test backend bằng engine giả (FakeEngine) — không cần repo vietsub_video, không gọi mạng.

Chạy: .venv\\Scripts\\python -m pytest -q"""
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from server.engine import EngineError, FakeEngine
from server.main import create_app
from server.settings import load_settings
from server.workflow import validate
from server.seed import vietsub_basic, vietsub_capcut

H = {"X-Requested-With": "vietsub-admin"}


def make(tmp_path, responses=None, env=None, http=None):
    s = load_settings({"DATA_DIR": str(tmp_path / "data"), "MEDIA_DIR": str(tmp_path / "media"),
                       "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_IDS": "", "WEBHOOK_SECRET": "",
                       "ADMIN_USERNAME": "", "ADMIN_PASSWORD": "", "ADMIN_DISPLAY_NAME": "", **(env or {})})
    eng = FakeEngine(responses or {})
    app = create_app(s, engine=eng, http=http, start_threads=False)
    c = TestClient(app)
    return c, app.state.api, eng


def ok_responses(check_errors=(0,)):
    seq = list(check_errors)

    def check(_args):
        n = seq.pop(0) if len(seq) > 1 else seq[0]
        return {"cues": 3, "src_cues": 3, "count_match": True, "errors": n, "warnings": 1, "items": [],
                "names_fixed": [{"i": 1, "wrong": "Kỷ Bạch", "right": "Quý Bạch", "n": 1}]}

    return {
        "download": {"video": "D:/m/tap1.mp4", "title": "Tập 1", "site": "Bilibili", "subs": ["D:/m/tap1.zh.srt"]},
        "translate": {"src": "D:/m/tap1.zh.srt", "vi": "D:/m/tap1.vi.srt", "cues": 3, "untranslated": []},
        "check": check,
        "render": {"out": "D:/m/tap1.vietsub.mp4", "size_mb": 12.3},
        "info": {"protocol": 1, "providers": []},
    }


def mp4_wf(api):
    return api.db.one("SELECT id FROM workflows WHERE name='Vietsub xuất MP4 tự động'")["id"]


def login_admin(c):
    r = c.post("/api/auth/setup", json={"username": "dev", "password": "matkhau123", "display_name": "Dev"}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()["user"]


# ---------------------------------------------------------------- đăng nhập
def test_phai_dang_nhap(tmp_path):
    c, api, _ = make(tmp_path)
    assert c.get("/api/auth/state").json()["needs_setup"] is True
    assert c.get("/api/jobs").status_code == 401
    login_admin(c)
    assert c.get("/api/auth/state").json()["user"]["role"] == "admin"
    assert c.get("/api/jobs").status_code == 200
    # chỉ tạo admin đầu tiên được một lần
    assert c.post("/api/auth/setup", json={"username": "x2", "password": "matkhau123"}, headers=H).status_code == 409
    c.post("/api/auth/logout", headers=H)
    assert c.get("/api/jobs").status_code == 401


def test_csrf_va_sai_mat_khau(tmp_path):
    c, api, _ = make(tmp_path)
    login_admin(c)
    assert c.post("/api/jobs", json={"link": "https://b23.tv/x"}).status_code == 403       # thiếu header
    c.post("/api/auth/logout", headers=H)
    for _ in range(5):
        assert c.post("/api/auth/login", json={"username": "dev", "password": "sai"}, headers=H).status_code == 401
    r = c.post("/api/auth/login", json={"username": "dev", "password": "matkhau123"}, headers=H)
    assert r.status_code == 429                                                             # bị khoá tạm


def test_mat_khau_luu_dang_bam(tmp_path):
    c, api, _ = make(tmp_path)
    login_admin(c)
    row = api.db.one("SELECT pw_hash FROM users WHERE username='dev'")
    assert row["pw_hash"].startswith("scrypt$") and "matkhau123" not in row["pw_hash"]
    tok = api.db.one("SELECT token_hash FROM sessions")["token_hash"]
    assert c.cookies.get("vs_session") != tok                                                # chỉ lưu sha256 của token


def test_member_khong_sua_duoc_quy_trinh(tmp_path):
    c, api, _ = make(tmp_path)
    login_admin(c)
    assert c.post("/api/users", json={"username": "ban", "password": "matkhau456"}, headers=H).status_code == 200
    c.post("/api/auth/logout", headers=H)
    assert c.post("/api/auth/login", json={"username": "ban", "password": "matkhau456"}, headers=H).status_code == 200
    wf = c.get("/api/workflows").json()[0]
    full = c.get(f"/api/workflows/{wf['id']}").json()
    r = c.put(f"/api/workflows/{wf['id']}", json={"name": "x", "graph": full["graph"]}, headers=H)
    assert r.status_code == 403
    assert c.get("/api/users").status_code == 403


def test_khong_ha_quyen_admin_cuoi(tmp_path):
    c, api, _ = make(tmp_path)
    me = login_admin(c)
    r = c.patch(f"/api/users/{me['id']}", json={"role": "member"}, headers=H)
    assert r.status_code == 400


ENV_ADMIN = {"ADMIN_USERNAME": "boss", "ADMIN_PASSWORD": "envpass123", "ADMIN_DISPLAY_NAME": "Chủ kênh"}


def test_admin_trong_env_dang_nhap_duoc(tmp_path):
    c, api, _ = make(tmp_path, env=ENV_ADMIN)
    st = c.get("/api/auth/state").json()
    assert st["needs_setup"] is False                                        # không hiện trang tạo admin
    assert c.post("/api/auth/setup", json={"username": "x", "password": "matkhau123"}, headers=H).status_code == 409
    r = c.post("/api/auth/login", json={"username": "boss", "password": "envpass123"}, headers=H)
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin" and r.json()["user"]["source"] == "env"
    assert c.get("/api/system").json()["admin_from_env"] is True


def test_admin_env_khong_sua_duoc_tren_giao_dien(tmp_path):
    c, api, _ = make(tmp_path, env=ENV_ADMIN)
    me = c.post("/api/auth/login", json={"username": "boss", "password": "envpass123"}, headers=H).json()["user"]
    assert c.post("/api/auth/password", json={"old": "envpass123", "new": "khac12345"}, headers=H).status_code == 400
    assert c.post(f"/api/users/{me['id']}/password", json={"new": "khac12345"}, headers=H).status_code == 400
    assert c.patch(f"/api/users/{me['id']}", json={"role": "member"}, headers=H).status_code == 400
    other = c.post("/api/users", json={"username": "phu", "password": "matkhau456", "role": "admin"}, headers=H).json()
    c.post("/api/auth/logout", headers=H)
    c.post("/api/auth/login", json={"username": "phu", "password": "matkhau456"}, headers=H)
    assert c.delete(f"/api/users/{me['id']}", headers=H).status_code == 400     # admin khác cũng không xoá được
    assert other["source"] == "db"


def test_doi_mat_khau_trong_env_roi_khoi_dong_lai(tmp_path):
    c, api, _ = make(tmp_path, env=ENV_ADMIN)
    assert c.post("/api/auth/login", json={"username": "boss", "password": "envpass123"}, headers=H).status_code == 200
    api.db.close()
    c2, api2, _ = make(tmp_path, env={**ENV_ADMIN, "ADMIN_PASSWORD": "moi456789"})   # khởi động lại, cùng database
    assert api2.db.one("SELECT COUNT(*) AS n FROM sessions")["n"] == 0             # phiên cũ bị xoá khi đổi mật khẩu .env
    assert c2.post("/api/auth/login", json={"username": "boss", "password": "envpass123"}, headers=H).status_code == 401
    assert c2.post("/api/auth/login", json={"username": "boss", "password": "moi456789"}, headers=H).status_code == 200
    assert api2.db.one("SELECT COUNT(*) AS n FROM users")["n"] == 1


def test_admin_env_mat_khau_yeu_thi_khong_chay(tmp_path):
    with pytest.raises(RuntimeError, match="không hợp lệ"):
        make(tmp_path, env={"ADMIN_USERNAME": "boss", "ADMIN_PASSWORD": "123"})
    with pytest.raises(RuntimeError, match="cả ADMIN_USERNAME"):
        make(tmp_path / "b", env={"ADMIN_USERNAME": "boss"})


# ---------------------------------------------------------------- quy trình
def test_quy_trinh_mau_hop_le():
    assert validate(vietsub_basic()) == []
    assert validate(vietsub_capcut()) == []
    bad = {"nodes": [{"id": "a", "type": "engine.download"}], "edges": [{"from": "a", "port": "nope", "to": "b"}]}
    errs = validate(bad)
    assert any("trigger" in e for e in errs) and any("không tồn tại" in e for e in errs)


def test_job_dung_o_cong_duyet_roi_xong(tmp_path):
    c, api, eng = make(tmp_path, ok_responses())
    login_admin(c)
    job = c.post("/api/jobs", json={"link": "https://www.bilibili.com/video/BV1ze4s6gEqA", "title": "Quý Bạch 1130",
                                    "labels": ["tu tiên"], "series": "Quy Bach", "workflow_id": mp4_wf(api)}, headers=H).json()
    assert job["state"] == "queued"
    assert api.runner.run_once()
    j = c.get(f"/api/jobs/{job['id']}").json()
    assert j["state"] == "waiting" and j["gate_node"] == "gate1"
    assert j["vars"]["report"]["names_fixed"] == 1
    assert [x[0] for x in eng.calls if x[0] != "episodes"] == ["download", "translate", "check"]
    assert "Quy Bach" in eng.calls[1][1][2]                        # thư mục bộ phim
    assert not any(x[0] == "render" for x in eng.calls)              # chưa duyệt thì chưa xuất
    r = c.post(f"/api/jobs/{job['id']}/approve", json={"note": "ok"}, headers=H)
    assert r.json()["state"] == "queued"
    assert api.runner.run_once()
    j = c.get(f"/api/jobs/{job['id']}").json()
    assert j["state"] == "waiting" and j["gate_node"] == "gate2"            # cổng 2: duyệt khung hình
    assert not any(x[0] == "render" for x in eng.calls)
    c.post(f"/api/jobs/{job['id']}/approve", json={}, headers=H)
    assert api.runner.run_once()
    j = c.get(f"/api/jobs/{job['id']}").json()
    assert j["state"] == "done" and j["vars"]["out"].endswith(".vietsub.mp4")
    assert any(e["kind"] == "approve" for e in j["events"])
    assert c.post(f"/api/jobs/{job['id']}/approve", json={}, headers=H).status_code == 409   # duyệt lại: không được


def test_con_loi_thi_dich_bu(tmp_path):
    c, api, eng = make(tmp_path, ok_responses(check_errors=(2, 0)))
    login_admin(c)
    job = c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H).json()
    api.runner.run_once()
    cmds = [x for x in eng.calls if x[0] != "episodes"]
    assert [x[0] for x in cmds if x[0] != "episodes"] == ["download", "translate", "check", "translate", "check"]
    assert "fix" in cmds[3][1]
    assert api.db.job(job["id"])["state"] == "waiting"


def test_yeu_cau_sua_quay_ve_dich(tmp_path):
    c, api, eng = make(tmp_path, ok_responses())
    login_admin(c)
    job = c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H).json()
    api.runner.run_once()
    c.post(f"/api/jobs/{job['id']}/reject", json={"note": "sai xưng hô"}, headers=H)
    api.runner.run_once()
    assert [x[0] for x in eng.calls][-2:] == ["translate", "check"]
    assert api.db.job(job["id"])["state"] == "waiting"


def test_loi_roi_chay_lai_tu_buoc_do(tmp_path):
    state = {"fail": True}
    resp = ok_responses()
    good = resp["translate"]

    def translate(_args):
        if state["fail"]:
            return EngineError("AI hết quota", 1)
        return good

    resp["translate"] = translate
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    job = c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H).json()
    api.runner.run_once()
    j = api.db.job(job["id"])
    assert j["state"] == "failed" and "quota" in j["error"]
    assert [x[0] for x in eng.calls].count("translate") == 2       # retries=1 -> 2 lần
    runs = api.db.q("SELECT node_id, status FROM node_runs WHERE job_id=?", (job["id"],))
    assert any(r["node_id"] == "errTg" for r in runs)              # nhánh Error Trigger có chạy
    state["fail"] = False
    assert c.post(f"/api/jobs/{job['id']}/retry", headers=H).status_code == 200
    api.runner.run_once()
    assert api.db.job(job["id"])["state"] == "waiting"
    assert [x[0] for x in eng.calls].count("download") == 1         # không tải lại


def test_dung_job(tmp_path):
    resp = ok_responses()
    resp["translate"] = EngineError("Đã dừng", 130)
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    job = c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H).json()
    api.runner.run_once()
    j = api.db.job(job["id"])
    assert j["state"] == "stopped" and j["cursor"][0]["node"] == "tr"


def test_tam_dung_job_dang_cho_va_tiep_tuc_sau_khoi_dong(tmp_path):
    c, api, _ = make(tmp_path, ok_responses())
    login_admin(c)
    jid = c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H).json()["id"]
    path = f"/api/jobs/{jid}"
    assert c.post(path + "/pause", headers=H).json()["state"] == "stopped"
    assert api.runner.run_once() is False

    fresh, fresh_api, eng = make(tmp_path, ok_responses())
    fresh.cookies.update(c.cookies)
    fresh_api.runner.recover()
    assert fresh.get(path).json()["state"] == "stopped"
    assert fresh_api.runner.run_once() is False
    assert fresh.post(path + "/resume", headers=H).json()["state"] == "queued"
    assert fresh_api.runner.run_once()
    assert sum(cmd == "download" for cmd, _ in eng.calls) == 1


def test_tam_dung_khi_dang_tai_va_chay_tiep_dung_buoc(tmp_path):
    responses = ok_responses()
    c, api, eng = make(tmp_path, responses)
    login_admin(c)
    jid = c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H).json()["id"]
    path = f"/api/jobs/{jid}"
    downloaded = eng.responses["download"]

    def tai_do(_args):
        assert c.post(path + "/pause", headers=H).json()["state"] == "pausing"
        assert c.post(path + "/resume", headers=H).status_code == 409
        assert api.executor.stop_event(jid).is_set()
        return EngineError("Đã tạm dừng", 130)

    eng.responses["download"] = tai_do
    api.runner.run_once()
    job = c.get(path).json()
    assert job["state"] == "stopped"
    assert job["cursor"] == [{"node": "dl"}]
    assert all(cmd != "translate" for cmd, _ in eng.calls)
    assert api.runner.run_once() is False

    eng.responses["download"] = downloaded
    assert c.post(path + "/resume", headers=H).status_code == 200
    assert api.runner.run_once()
    assert not api.executor.stop_event(jid).is_set()
    downloads = [args for cmd, args in eng.calls if cmd == "download"]
    assert len(downloads) == 2 and downloads[0] == downloads[1]
    assert sum(run["node_type"] == "trigger.manual" for run in c.get(path).json()["runs"]) == 1


def test_sai_tham_so_khong_thu_lai(tmp_path):
    resp = ok_responses()
    resp["download"] = EngineError("link sai", 2)
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H)
    api.runner.run_once()
    assert [x[0] for x in eng.calls].count("download") == 1


# ---------------------------------------------------------------- dò logo, ảnh xem thử, mẫu theo bộ phim
def preview_responses(tmp_path, regions=None):
    shots = tmp_path / "shots"
    shots.mkdir(exist_ok=True)
    for k in ("raw", "before", "after"):
        (shots / f"{k}_1.jpg").write_bytes(b"\xff\xd8\xff\xe0JPGDATA")
    resp = ok_responses()
    resp["detect-logo"] = {"regions": regions if regions is not None else
                           [{"x_pct": 78, "y_pct": 1, "w_pct": 20, "h_pct": 10, "start": 0, "end": 0, "score": 0.1}],
                           "frames": 36, "note": ""}
    resp["preview"] = {"frames": [{"at": 30, **{k: str(shots / f"{k}_1.jpg") for k in ("raw", "before", "after")}}],
                       "width": 1920, "height": 1080, "duration": 120,
                       "applied": {"cover": {"mode": "blur"}, "regions": 1, "logo": {"path": ""}}}
    return resp


def run_to_frame_gate(c, api, series="Quy Bach", workflow_id=None):
    job = c.post("/api/jobs", json={"link": "https://b23.tv/abc", "series": series,
                                    "workflow_id": workflow_id or mp4_wf(api)}, headers=H).json()
    api.runner.run_once()                                               # dừng ở duyệt phụ đề
    c.post(f"/api/jobs/{job['id']}/approve", json={}, headers=H)
    api.runner.run_once()                                               # dò logo + xem thử -> dừng ở duyệt khung hình
    return job["id"]


def test_kiem_tra_khung_hinh_gui_anh_telegram_va_luu_mau(tmp_path):
    sent = []

    def http(url, body, headers):
        sent.append((url, headers.get("Content-Type", ""), body))
        return 200, '{"ok":true}'

    c, api, eng = make(tmp_path, preview_responses(tmp_path), env={"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_IDS": "111"},
                       http=http)
    login_admin(c)
    hook = api.db.one("SELECT * FROM hooks WHERE event='gate.waiting'")
    api.db.update("hooks", hook["id"], enabled=1)
    jid = run_to_frame_gate(c, api)
    j = c.get(f"/api/jobs/{jid}").json()
    assert j["state"] == "waiting" and j["gate_node"] == "gate2"
    ov = j["vars"]["render_overrides"]
    assert ov["regions"][0]["x_pct"] == 78 and ov["regions"][0]["mode"] == "blur" and ov["cover"]["mode"] == "blur"
    import time as _t
    for _ in range(60):
        if any("sendPhoto" in u for u, _, _ in sent) and sum("sendMessage" in u for u, _, _ in sent) >= 2:
            break
        _t.sleep(0.05)
    photos = [s for s in sent if "sendPhoto" in s[0]]
    assert photos and photos[0][1].startswith("multipart/form-data") and b"JPGDATA" in photos[0][2]
    buttons = [b["reply_markup"]["inline_keyboard"][0][1]["text"]
               for u, _, b in sent if "sendMessage" in u and isinstance(b, dict) and "reply_markup" in b]
    assert buttons and "Sửa vùng" in buttons[-1]
    c.post(f"/api/jobs/{jid}/approve", json={}, headers=H)
    api.runner.run_once()
    assert api.db.job(jid)["state"] == "done"
    render_args = [a for cmd, a in eng.calls if cmd == "render"][-1]
    assert "--overrides" in render_args
    assert api.db.preset("Quy Bach")["regions"][0]["x_pct"] == 78           # lưu mẫu cho bộ phim
    # tập sau cùng bộ: dùng mẫu, không dò logo lại
    n_detect = sum(1 for cmd, _ in eng.calls if cmd == "detect-logo")
    jid2 = run_to_frame_gate(c, api)
    assert sum(1 for cmd, _ in eng.calls if cmd == "detect-logo") == n_detect
    assert api.db.job(jid2)["vars"]["logo_detect"]["from_preset"] is True


def test_sua_vung_tao_lai_anh_va_xem_anh(tmp_path):
    c, api, eng = make(tmp_path, preview_responses(tmp_path, regions=[]))
    login_admin(c)
    jid = run_to_frame_gate(c, api, series="")
    r = c.get(f"/api/jobs/{jid}/preview/0/after")
    assert r.status_code == 200 and r.content.startswith(b"\xff\xd8")
    assert c.get(f"/api/jobs/{jid}/preview/0/khac").status_code == 404
    assert c.get(f"/api/jobs/{jid}/preview/5/after").status_code == 404
    ov = {"cover": {"mode": "erase", "y_pct": 85, "h_pct": 10},
          "regions": [{"x_pct": 2, "y_pct": 2, "w_pct": 15, "h_pct": 8, "mode": "blur"}],
          "logo": {"path": "D:/kenh/logo.png", "pos": "tl", "size": 10}}
    r = c.put(f"/api/jobs/{jid}/overrides", json={"overrides": ov}, headers=H)
    assert r.status_code == 200 and r.json()["vars"]["render_overrides"]["regions"][0]["w_pct"] == 15
    n_prev = sum(1 for cmd, _ in eng.calls if cmd == "preview")
    r = c.post(f"/api/jobs/{jid}/preview", headers=H)
    assert r.status_code == 200 and r.json()["state"] == "waiting"           # vẫn chờ duyệt
    prev_args = [a for cmd, a in eng.calls if cmd == "preview"][-1]
    assert sum(1 for cmd, _ in eng.calls if cmd == "preview") == n_prev + 1 and "--overrides" in prev_args
    bad = c.put(f"/api/jobs/{jid}/overrides", json={"overrides": {"regions": [{"x_pct": 1, "y_pct": 1, "w_pct": 5,
                                                                              "h_pct": 5, "mode": "nuke"}]}}, headers=H)
    assert bad.status_code == 400
    bad = c.put(f"/api/jobs/{jid}/overrides", json={"overrides": {"logo": {"path": "C:/x/virus.exe"}}}, headers=H)
    assert bad.status_code == 400


def test_quy_trinh_mac_dinh_ket_thuc_bang_goi_capcut(tmp_path):
    resp = preview_responses(tmp_path)
    resp["capcut-pack"] = {"dir": "D:/m/tap1_capcut", "files": {"srt": "D:/m/tap1_capcut/tap1.vi.srt"}, "cues": 3}
    resp["suggest"] = suggest_response(tmp_path)
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    default = c.get("/api/workflows").json()[0]
    assert default["name"] == "Vietsub → Gói CapCut"
    wf = c.get(f"/api/workflows/{default['id']}").json()
    pack = next(n for n in wf["graph"]["nodes"] if n["type"] == "engine.capcut_pack")
    pack["params"].update(speed=0.8, voice="vieneu", voice_speed=120, bgm=True)
    assert c.put(f"/api/workflows/{default['id']}", json={"name": wf["name"], "graph": wf["graph"]}, headers=H).status_code == 200
    jid = run_to_frame_gate(c, api, workflow_id=default["id"])
    c.post(f"/api/jobs/{jid}/approve", json={}, headers=H)         # duyệt khung hình -> Gói CapCut
    api.runner.run_once()
    j = api.db.job(jid)
    assert j["state"] == "waiting" and j["cursor"][0]["node"] == "gate3" and j["vars"]["capcut_dir"] == "D:/m/tap1_capcut"
    args = [a for cmd, a in eng.calls if cmd == "capcut-pack"][-1]
    assert args[args.index("--speed") + 1] == "0.8" and "--bgm" in args and "--overrides" in args
    assert args[args.index("--voice") + 1] == "auto" and args[args.index("--voice-speed") + 1] == "1.2"
    assert not any(cmd == "render" for cmd, _ in eng.calls)        # không tự in phụ đề
    assert api.db.preset("Quy Bach")                                 # vẫn lưu mẫu bộ phim
    sug = [a for cmd, a in eng.calls if cmd == "suggest"][-1]       # Tiêu đề & thumbnail sau Gói CapCut
    assert sug[0] == "D:/m/tap1.vi.srt" and sug[sug.index("--out") + 1].replace("\\", "/") == "D:/m/tap1_capcut/goi_y"
    assert sug[sug.index("--frames") + 1] == "8" and "--overrides" in sug and "--no-ai" not in sug
    assert j["vars"]["suggest_title"] == "Bái Sư Tôn Tuyệt Sắc" and j["vars"]["suggest"]["motifs"] == ["su_ton"]
    # ảnh khung hình phục vụ qua API, chỉ đúng file trong vars
    r = c.get(f"/api/jobs/{jid}/suggest/frame/0")
    assert r.status_code == 200 and r.content.startswith(b"\xff\xd8")
    assert c.get(f"/api/jobs/{jid}/suggest/frame/5").status_code == 404
    c.post(f"/api/jobs/{jid}/approve", json={}, headers=H)          # đã xuất trong CapCut
    api.runner.run_once()
    assert api.db.job(jid)["state"] == "done"


def suggest_response(tmp_path):
    f = tmp_path / "shots" / "khung_01_00m16s.jpg"
    f.parent.mkdir(exist_ok=True)
    f.write_bytes(b"\xff\xd8\xff\xe0JPGDATA")
    return {"titles": ["Bái Sư Tôn Tuyệt Sắc", "Tiêu đề 2"], "description": "Mô tả", "hashtags": ["#tutien"],
            "thumbnail_text": ["SƯ TÔN\nTUYỆT SẮC"], "thumbnail_prompt": "16:9 donghua", "motifs": ["su_ton"],
            "frames": [{"at": 16.0, "path": str(f), "score": 9.1}], "dir": "D:/m/tap1_capcut/goi_y"}


def test_goi_y_tieu_de_loi_ai_khong_dung_job(tmp_path):
    resp = preview_responses(tmp_path)
    resp["capcut-pack"] = {"dir": "D:/m/tap1_capcut", "files": {}, "cues": 3}
    resp["suggest"] = EngineError("Chưa có API key nào", 3)
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    default = c.get("/api/workflows").json()[0]
    jid = run_to_frame_gate(c, api, workflow_id=default["id"])
    c.post(f"/api/jobs/{jid}/approve", json={}, headers=H)
    api.runner.run_once()
    j = api.db.job(jid)
    assert j["state"] == "waiting" and j["cursor"][0]["node"] == "gate3"          # vẫn tới bước xuất trong CapCut
    assert "API key" in j["vars"]["suggest"]["error"]


def test_seed_v4_chen_goi_y_vao_quy_trinh_chua_sua(tmp_path):
    from server.seed import _seed_v4, vietsub_capcut_v3
    c, api, _ = make(tmp_path)
    db = api.db
    import time as _t
    old_id = db.insert("workflows", name="cũ", description="", graph=vietsub_capcut_v3(), active=1,
                       created_at=_t.time(), updated_at=_t.time())
    edited = vietsub_capcut_v3()
    edited["nodes"][0]["name"] = "đã sửa tay"
    edited_id = db.insert("workflows", name="sửa tay", description="", graph=edited, active=1,
                          created_at=_t.time(), updated_at=_t.time())
    db.meta_set("seeded_v4", "0")
    _seed_v4(db)
    g_old = db.one("SELECT graph FROM workflows WHERE id=?", (old_id,))["graph"]
    g_edit = db.one("SELECT graph FROM workflows WHERE id=?", (edited_id,))["graph"]
    assert any(n["type"] == "engine.suggest" for n in g_old["nodes"]) and validate(g_old) == []
    assert not any(n["type"] == "engine.suggest" for n in g_edit["nodes"])


def test_member_khong_sua_mau_bo_phim(tmp_path):
    c, api, _ = make(tmp_path)
    login_admin(c)
    assert c.put("/api/series-presets/Quy%20Bach", json={"overrides": {"cover": {"mode": "blur"}}}, headers=H).status_code == 200
    assert c.get("/api/series-presets").json()[0]["series"] == "Quy Bach"
    c.post("/api/users", json={"username": "ban", "password": "matkhau456"}, headers=H)
    c.post("/api/auth/logout", headers=H)
    c.post("/api/auth/login", json={"username": "ban", "password": "matkhau456"}, headers=H)
    assert c.put("/api/series-presets/Quy%20Bach", json={"overrides": {}}, headers=H).status_code == 403
    assert c.delete("/api/series-presets/Quy%20Bach", headers=H).status_code == 403


# ---------------------------------------------------------------- hook
def test_webhook_ky_hmac(tmp_path):
    sent = []

    def http(url, body, headers):
        sent.append((url, body, headers))
        return 200, "ok"

    c, api, _ = make(tmp_path, ok_responses(), env={"WEBHOOK_SECRET": "bimat"}, http=http)
    login_admin(c)
    h = c.post("/api/hooks", json={"name": "n8n", "event": "gate.waiting", "action": "webhook",
                                   "config": {"url": "http://localhost:5678/webhook/x"}}, headers=H).json()
    c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H)
    api.runner.run_once()
    import time
    for _ in range(50):
        if sent:
            break
        time.sleep(0.05)
    assert sent, "webhook chưa được gọi"
    url, body, headers = sent[0]
    want = "sha256=" + hmac.new(b"bimat", body, hashlib.sha256).hexdigest()
    assert headers["X-Vietsub-Signature"] == want and json.loads(body)["event"] == "gate.waiting"
    dl = c.get("/api/hook-deliveries").json()
    assert any(d["hook_id"] == h["id"] and d["ok"] for d in dl)


def test_hook_sai_su_kien_bi_tu_choi(tmp_path):
    c, api, _ = make(tmp_path)
    login_admin(c)
    r = c.post("/api/hooks", json={"event": "abc", "action": "telegram"}, headers=H)
    assert r.status_code == 400


def test_telegram_chi_duyet_nguoi_da_lien_ket(tmp_path):
    c, api, _ = make(tmp_path, ok_responses(), env={"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_IDS": "111"})
    login_admin(c)
    replies = []
    api.bot.http_get = lambda url, params: replies.append(params) or {"ok": True}
    job = c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H).json()
    api.runner.run_once()
    cb = {"callback_query": {"id": "1", "data": f"ok:{job['id']}:gate1", "from": {"id": 999},
                             "message": {"chat": {"id": 111}}}}
    api.bot.handle(cb)
    assert api.db.job(job["id"])["state"] == "waiting"             # 999 chưa liên kết tài khoản
    me = api.db.one("SELECT id FROM users WHERE username='dev'")
    api.auth.update_user(me["id"], telegram_id=999)
    api.bot.handle(cb)
    assert api.db.job(job["id"])["state"] == "queued"
    # chat lạ gửi link: không tạo job
    n = api.db.one("SELECT COUNT(*) AS n FROM jobs")["n"]
    api.bot.handle({"message": {"chat": {"id": 222}, "from": {"id": 5}, "text": "https://b23.tv/zzz"}})
    assert api.db.one("SELECT COUNT(*) AS n FROM jobs")["n"] == n


@pytest.mark.parametrize("path", ["/api/jobs", "/api/workflows", "/api/hooks", "/api/system"])
def test_api_can_dang_nhap(tmp_path, path):
    c, _, _ = make(tmp_path)
    assert c.get(path).status_code == 401


# ---------------------------------------------------------------- một link nhiều tập
def series_info(n=12, current=4):
    return {"site": "Bilibili", "title": "黑暗裁决", "kind": "season", "count": n, "current": current,
            "episodes": [{"n": i, "url": f"https://www.bilibili.com/video/BV{i:010d}", "title": f"{i:02d} · tập {i}",
                          "duration": 120} for i in range(1, n + 1)]}


def test_chon_tap():
    from server.episodes import parse, split_note
    assert parse("", 5) == [1, 2, 3, 4, 5] and parse("tất cả", 3) == [1, 2, 3]
    assert parse("3-5", 10) == [3, 4, 5] and parse("1,3, 5-6", 10) == [1, 3, 5, 6] and parse("8-20", 10) == [8, 9, 10]
    assert parse("này", 10, current=4) == [4] and parse("10-8", 12) == [8, 9, 10]
    with pytest.raises(ValueError):
        parse("abc", 5)
    with pytest.raises(ValueError):
        parse("20-30", 5)
    assert split_note("tập 1-10 sư tôn, hài") == ("1-10", "sư tôn, hài")
    assert split_note("nam chính Quý Bạch") == ("", "nam chính Quý Bạch")
    assert split_note("hài tap 2,4") == ("2,4", "hài")


def test_link_nhieu_tap_tao_moi_tap_mot_job(tmp_path):
    resp = ok_responses()
    resp["episodes"] = series_info()
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    r = c.post("/api/jobs", json={"link": "https://b23.tv/abc", "episodes": "2-4", "note": "sư tôn"}, headers=H)
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d["batch"]) == 3 and d["episodes_total"] == 12
    jobs = [api.db.job(i) for i in d["batch"]]
    assert [j["title"] for j in jobs] == ["黑暗裁决 - Tập 2", "黑暗裁决 - Tập 3", "黑暗裁决 - Tập 4"]
    assert all(j["series"] == "黑暗裁决" and j["note"] == "sư tôn" for j in jobs)
    assert jobs[0]["link"].endswith("BV0000000002")
    api.runner.run_once()                                           # tập 2 chạy trước, tải đúng link của tập
    assert [a for cmd, a in eng.calls if cmd == "download"][0][0].endswith("BV0000000002")
    # để trống = cả bộ; vượt giới hạn -> báo cách chia
    assert len(c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H).json()["batch"]) == 12
    c2, api2, _ = make(tmp_path / "b", resp, env={"MAX_EPISODES": "5"})
    login_admin(c2)
    bad = c2.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H)
    assert bad.status_code == 400 and "1-5" in bad.json()["detail"]
    assert c2.post("/api/jobs", json={"link": "https://b23.tv/abc", "episodes": "xyz"}, headers=H).status_code == 400


def test_link_mot_tap_hoac_engine_loi_van_tao_mot_job(tmp_path):
    resp = ok_responses()
    resp["episodes"] = EngineError("mạng lỗi", 1)
    c, api, _ = make(tmp_path, resp)
    login_admin(c)
    d = c.post("/api/jobs", json={"link": "https://b23.tv/abc", "title": "Thử"}, headers=H).json()
    assert d["batch"] == [d["id"]] and d["title"] == "Thử"


def test_telegram_gui_link_nhieu_tap(tmp_path):
    resp = ok_responses()
    resp["episodes"] = series_info()
    c, api, _ = make(tmp_path, resp, env={"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_IDS": "111"})
    login_admin(c)
    replies = []
    api.bot.http_get = lambda url, params: replies.append(params) or {"ok": True}
    api.bot.handle({"message": {"chat": {"id": 111}, "from": {"id": 5}, "text": "https://b23.tv/abc tập 1-3 sư tôn"}})
    rows = api.db.q("SELECT title, note, labels FROM jobs ORDER BY id")
    assert [r["title"] for r in rows] == [f"黑暗裁决 - Tập {i}" for i in (1, 2, 3)] and rows[0]["note"] == "sư tôn"
    assert "3/12 tập" in replies[-1]["text"]
    api.bot.handle({"message": {"chat": {"id": 111}, "from": {"id": 5}, "text": "https://b23.tv/abc tập 50-60"}})
    assert "Không tạo được job" in replies[-1]["text"]


# ---------------------------------------------------------------- key AI
def test_quan_ly_key_ai(tmp_path):
    st = {"providers": [{"name": "Groq (miễn phí)", "free": True, "keys": [{"n": 1, "tail": "1111"}]}], "in_use": [], "problem": "x"}

    def add(args):
        if args[0] == "sai":
            return EngineError("Groq (miễn phí): HTTP 401: key không đúng", 3)
        return {"provider": "Groq (miễn phí)", "check": "model ok", "entry": {}, "state": st}

    c, api, eng = make(tmp_path, {"ai-keys": st, "ai-key-add": add, "ai-key-set": {"state": st},
                                  "ai-key-test": {"results": [], "ok": 0, "total": 0}})
    login_admin(c)
    assert c.get("/api/ai-keys").json()["providers"][0]["keys"][0]["tail"] == "1111"
    r = c.post("/api/ai-keys", json={"key": "gsk_abc"}, headers=H)
    assert r.status_code == 200 and eng.calls[-1] == ("ai-key-add", ["gsk_abc", "--provider", "auto"])
    r = c.post("/api/ai-keys", json={"key": "sai"}, headers=H)
    assert r.status_code == 400 and "401" in r.json()["detail"]
    assert c.post("/api/ai-keys", json={"key": "a b"}, headers=H).status_code == 400
    r = c.patch("/api/ai-keys/Groq (miễn phí)", json={"enabled": True, "remove": [2]}, headers=H)
    assert r.status_code == 200 and eng.calls[-1] == ("ai-key-set", ["Groq (miễn phí)", "--enable", "--remove", "2"])
    assert c.post("/api/ai-keys/test?provider=groq", headers=H).status_code == 200
    assert eng.calls[-1] == ("ai-key-test", ["groq"])


def test_member_chi_xem_key_ai(tmp_path):
    c, api, eng = make(tmp_path, {"ai-keys": {"providers": [], "in_use": [], "problem": ""}})
    login_admin(c)
    c.post("/api/users", json={"username": "mem", "password": "matkhau123", "display_name": "M", "role": "member"}, headers=H)
    c.post("/api/auth/logout", headers=H)
    c.post("/api/auth/login", json={"username": "mem", "password": "matkhau123"}, headers=H)
    assert c.get("/api/ai-keys").status_code == 200
    assert c.post("/api/ai-keys", json={"key": "gsk_x"}, headers=H).status_code == 403


# ---------------------------------------------------------------- logo kênh
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40


def test_logo_kenh_tai_len_dat_mac_dinh_va_chen_vao_job(tmp_path):
    import base64
    c, api, eng = make(tmp_path, preview_responses(tmp_path))
    login_admin(c)
    r = c.post("/api/logos", json={"name": "Kênh Của Tôi.png", "data": "data:image/png;base64," + base64.b64encode(PNG).decode()},
               headers=H)
    assert r.status_code == 200, r.text
    logo = r.json()["saved"]
    assert logo["name"].endswith(".png") and c.get(f"/api/logos/file/{logo['name']}").content == PNG
    bad = c.post("/api/logos", json={"name": "x.png", "data": base64.b64encode(b"<svg>hack</svg>").decode()}, headers=H)
    assert bad.status_code == 400
    assert c.get("/api/logos/file/..%2F..%2Fdashboard.db").status_code == 404
    assert c.put("/api/logos/default", json={"path": "C:/khac/logo.png", "pos": "tr"}, headers=H).status_code == 400
    r = c.put("/api/logos/default", json={"path": logo["path"], "pos": "br", "size": 15, "opacity": 80}, headers=H)
    assert r.json()["default"]["pos"] == "br"
    jid = run_to_frame_gate(c, api, series="Bo Moi")
    ov = api.db.job(jid)["vars"]["render_overrides"]
    assert ov["logo"] == {"path": logo["path"], "pos": "br", "size": 15, "opacity": 80}
    # xoá logo đang là mặc định -> bỏ mặc định
    r = c.delete(f"/api/logos/{logo['name']}", headers=H)
    assert r.json()["default"] is None and r.json()["logos"] == []


def test_member_khong_tai_logo(tmp_path):
    import base64
    c, api, _ = make(tmp_path)
    login_admin(c)
    c.post("/api/users", json={"username": "mem", "password": "matkhau123", "role": "member"}, headers=H)
    c.post("/api/auth/logout", headers=H)
    c.post("/api/auth/login", json={"username": "mem", "password": "matkhau123"}, headers=H)
    assert c.get("/api/logos").status_code == 200
    assert c.post("/api/logos", json={"data": base64.b64encode(PNG).decode()}, headers=H).status_code == 403


# ---------------------------------------------------------------- cắt bỏ đoạn
def test_cat_bo_doan_cuoi(tmp_path):
    resp = preview_responses(tmp_path)
    media = tmp_path / "m"
    media.mkdir()
    for f in ("tap1.mp4", "tap1.zh.srt", "tap1.vi.srt", "tap1_cat.mp4"):
        (media / f).write_text("x", encoding="utf-8")
    resp["download"] = {"video": str(media / "tap1.mp4"), "title": "T", "site": "Bilibili", "subs": [str(media / "tap1.zh.srt")]}
    resp["translate"] = {"src": str(media / "tap1.zh.srt"), "vi": str(media / "tap1.vi.srt"), "cues": 3, "untranslated": []}

    def cut(args):
        if args[2] == "sai":
            return EngineError("Không hiểu “sai”", 2)
        return {"video": str(media / "tap1_cat.mp4"), "removed": [[625, 700]], "duration": 700, "new_duration": 625,
                "subs": {str(media / "tap1.zh.srt"): str(media / "tap1_cat.zh.srt"),
                         str(media / "tap1.vi.srt"): str(media / "tap1_cat.vi.srt")}}

    resp["cut"] = cut
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    jid = run_to_frame_gate(c, api)
    assert c.post(f"/api/jobs/{jid}/cut", json={"remove": "sai"}, headers=H).status_code == 400
    n_prev = sum(1 for cmd, _ in eng.calls if cmd == "preview")
    r = c.post(f"/api/jobs/{jid}/cut", json={"remove": "10:25-hết"}, headers=H)
    assert r.status_code == 200, r.text
    assert eng.calls[-2][0] == "cut" and eng.calls[-2][1][:3] == [str(media / "tap1.mp4"), "--remove", "10:25-hết"]
    v = api.db.job(jid)["vars"]
    assert v["video"].endswith("tap1_cat.mp4") and v["vi"].endswith("tap1_cat.vi.srt") and v["src"].endswith("tap1_cat.zh.srt")
    assert sum(1 for cmd, _ in eng.calls if cmd == "preview") == n_prev + 1 and api.db.job(jid)["state"] == "waiting"
    # duyệt -> xong; cắt lại khi đã xong -> chạy lại từ Dò logo, dừng ở cổng duyệt khung hình
    c.post(f"/api/jobs/{jid}/approve", json={}, headers=H)
    api.runner.run_once()
    assert api.db.job(jid)["state"] == "done"
    r = c.post(f"/api/jobs/{jid}/cut", json={"remove": "0-5"}, headers=H)
    assert "Dò logo" in r.json()["cut_message"] and api.db.job(jid)["state"] == "queued"
    api.runner.run_once()
    assert api.db.job(jid)["state"] == "waiting" and api.db.job(jid)["vars"]["cut"]["from"].endswith("tap1.mp4")
    # chạy lại từ đầu: tải xong vẫn dùng bản đã cắt
    c.post(f"/api/jobs/{jid}/close", json={}, headers=H)
    api.db.update_job(jid, state="stopped")
    c.post(f"/api/jobs/{jid}/restart", headers=H)
    api.runner.run_once()
    assert api.db.job(jid)["vars"]["video"].endswith("tap1_cat.mp4")


# ---------------------------------------------------------------- prompt dịch
def test_prompt_chung_bo_phim_va_ghi_chu_dich_lai(tmp_path):
    seen = []

    def translate(args):
        i = args.index("--prompt") if "--prompt" in args else -1
        seen.append(open(args[i + 1], encoding="utf-8").read() if i >= 0 else "")
        return {"src": "D:/m/tap1.zh.srt", "vi": "D:/m/tap1.vi.srt", "cues": 3, "untranslated": []}

    resp = ok_responses()
    resp["translate"] = translate
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    assert "Kim Đan" in c.get("/api/prompts").json()["template"]
    c.put("/api/prompts/global", json={"text": "# ghi chú\nXưng hô huynh muội"}, headers=H)
    r = c.put("/api/prompts/series/Quy Bach", json={
        "prompt": "Nam chính tên Quý Bạch", "glossary": [{"src": "季白", "vi": "Quý Bạch"}, {"src": "", "vi": "bỏ"}],
        "fixes": [{"wrong": "Kỷ Bạch", "right": "Quý Bạch"}]}, headers=H)
    assert r.status_code == 200 and r.json()["glossary"] == [{"src": "季白", "vi": "Quý Bạch", "note": ""}]
    d = tmp_path / "media" / "Quy Bach"
    assert json.loads((d / "thuat_ngu.json").read_text(encoding="utf-8"))["terms"][0]["vi"] == "Quý Bạch"
    assert json.loads((d / "sua_ten.json").read_text(encoding="utf-8"))["fix"][0]["right"] == "Quý Bạch"
    assert c.get("/api/prompts").json()["global"].endswith("huynh muội")
    job = c.post("/api/jobs", json={"link": "https://b23.tv/abc", "series": "Quy Bach", "workflow_id": mp4_wf(api)},
                 headers=H).json()
    api.runner.run_once()
    assert "Xưng hô huynh muội" in seen[-1] and "Nam chính tên Quý Bạch" in seen[-1]
    c.post(f"/api/jobs/{job['id']}/reject", json={"note": "Gọi nữ chính là sư tỷ"}, headers=H)
    api.runner.run_once()
    assert "Gọi nữ chính là sư tỷ" in seen[-1]
    assert c.put("/api/prompts/series/..", json={}, headers=H).status_code in (400, 404, 405)
    from server.prompts import film_dir
    with pytest.raises(ValueError):
        film_dir(tmp_path, "..")


# ---------------------------------------------------------------- ô chat của job
def test_chat_de_xuat_roi_moi_lam(tmp_path):
    resp = preview_responses(tmp_path)
    media = tmp_path / "m"
    media.mkdir()
    (media / "tap1.mp4").write_text("x", encoding="utf-8")
    (media / "tap1_cat.mp4").write_text("x", encoding="utf-8")
    srt_ = "1\r\n00:00:01,000 --> 00:00:02,000\r\n{}\r\n\r\n2\r\n00:00:03,000 --> 00:00:04,000\r\n{}\r\n"
    (media / "tap1.zh.srt").write_text(srt_.format("季白来了", "你好"), encoding="utf-8")
    (media / "tap1.vi.srt").write_text(srt_.format("Kỷ Bạch tới rồi", "Xin chào"), encoding="utf-8-sig")
    resp["download"] = {"video": str(media / "tap1.mp4"), "title": "T", "site": "Bilibili", "subs": []}
    resp["translate"] = {"src": str(media / "tap1.zh.srt"), "vi": str(media / "tap1.vi.srt"), "cues": 2, "untranslated": []}
    resp["cut"] = {"video": str(media / "tap1_cat.mp4"), "subs": {}, "removed": [[625, 700]], "duration": 700, "new_duration": 625}
    answers = []
    asked = []

    def ask(args):
        asked.append(open(args[args.index("--user-file") + 1], encoding="utf-8").read())
        return {"text": answers.pop(0), "provider": "Groq"}

    resp["ask"] = ask
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    jid = run_to_frame_gate(c, api)
    answers.append('```json\n{"reply": "Sẽ đổi logo và cắt đoạn cuối", "actions": ['
                   '{"type": "logo", "pos": "tl"}, {"type": "cut", "remove": "10:25-hết"}, {"type": "xoa_het"},'
                   '{"type": "edit_line", "n": 2, "text": "Chào huynh"}, {"type": "fix_name", "wrong": "Kỷ Bạch", "right": "Quý Bạch"}]}\n```')
    r = c.post(f"/api/jobs/{jid}/chat", json={"message": "logo sang trái, bỏ từ 10:25, câu 2 gọi huynh, Kỷ Bạch là Quý Bạch"},
               headers=H)
    assert r.status_code == 200, r.text
    plan = r.json()
    assert [a["type"] for a in plan["actions"]] == ["logo", "cut", "edit_line", "fix_name"]
    assert "季白来了 | Kỷ Bạch tới rồi" in asked[-1]                     # AI thấy phụ đề gốc | dịch
    assert not any(cmd == "cut" for cmd, _ in eng.calls)                 # chưa làm gì khi chưa bấm Làm
    n_prev = sum(1 for cmd, _ in eng.calls if cmd == "preview")
    r = c.post(f"/api/jobs/{jid}/chat/apply", json={"id": plan["id"]}, headers=H)
    assert r.status_code == 200 and not r.json()["failed"], r.text
    v = api.db.job(jid)["vars"]
    assert v["render_overrides"]["logo"]["pos"] == "tl" and v["video"].endswith("tap1_cat.mp4")
    vi = (media / "tap1.vi.srt").read_text(encoding="utf-8-sig")
    assert "Chào huynh" in vi and "Quý Bạch tới rồi" in vi
    assert sum(1 for cmd, _ in eng.calls if cmd == "preview") > n_prev
    assert c.post(f"/api/jobs/{jid}/chat/apply", json={"id": plan["id"]}, headers=H).status_code == 409   # không làm 2 lần
    # AI trả lời không phải JSON -> chỉ là câu trả lời, không có việc
    answers.append("Bạn muốn cắt từ phút nào?")
    r = c.post(f"/api/jobs/{jid}/chat", json={"message": "cắt đi"}, headers=H).json()
    assert r["actions"] == [] and "phút nào" in r["reply"]
    kinds = [e["kind"] for e in c.get(f"/api/jobs/{jid}").json()["events"]]
    assert kinds.count("chat_user") == 2 and "chat_done" in kinds


def test_chat_dich_lai_o_cong_duyet_phu_de(tmp_path):
    seen = []

    def translate(args):
        i = args.index("--prompt") if "--prompt" in args else -1
        seen.append(open(args[i + 1], encoding="utf-8").read() if i >= 0 else "")
        return {"src": "D:/m/tap1.zh.srt", "vi": "D:/m/tap1.vi.srt", "cues": 3, "untranslated": []}

    resp = ok_responses()
    resp["translate"] = translate
    resp["ask"] = {"text": '{"reply": "Dịch lại", "actions": [{"type": "retranslate", "note": "xưng hô huynh muội"}]}'}
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    job = c.post("/api/jobs", json={"link": "https://b23.tv/abc", "workflow_id": mp4_wf(api)}, headers=H).json()
    api.runner.run_once()
    assert api.db.job(job["id"])["state"] == "waiting"
    plan = c.post(f"/api/jobs/{job['id']}/chat", json={"message": "dịch lại, xưng huynh muội"}, headers=H).json()
    c.post(f"/api/jobs/{job['id']}/chat/apply", json={"id": plan["id"]}, headers=H)
    api.runner.run_once()
    assert "xưng hô huynh muội" in seen[-1]
