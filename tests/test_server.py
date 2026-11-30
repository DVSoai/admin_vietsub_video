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
from server.seed import vietsub_basic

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
    bad = {"nodes": [{"id": "a", "type": "engine.download"}], "edges": [{"from": "a", "port": "nope", "to": "b"}]}
    errs = validate(bad)
    assert any("trigger" in e for e in errs) and any("không tồn tại" in e for e in errs)


def test_job_dung_o_cong_duyet_roi_xong(tmp_path):
    c, api, eng = make(tmp_path, ok_responses())
    login_admin(c)
    job = c.post("/api/jobs", json={"link": "https://www.bilibili.com/video/BV1ze4s6gEqA", "title": "Quý Bạch 1130",
                                    "labels": ["tu tiên"], "series": "Quy Bach"}, headers=H).json()
    assert job["state"] == "queued"
    assert api.runner.run_once()
    j = c.get(f"/api/jobs/{job['id']}").json()
    assert j["state"] == "waiting" and j["gate_node"] == "gate1"
    assert j["vars"]["report"]["names_fixed"] == 1
    assert [x[0] for x in eng.calls] == ["download", "translate", "check"]
    assert "Quy Bach" in eng.calls[0][1][2]                         # thư mục bộ phim
    assert not any(x[0] == "render" for x in eng.calls)              # chưa duyệt thì chưa xuất
    r = c.post(f"/api/jobs/{job['id']}/approve", json={"note": "ok"}, headers=H)
    assert r.json()["state"] == "queued"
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
    cmds = [x for x in eng.calls]
    assert [x[0] for x in cmds] == ["download", "translate", "check", "translate", "check"]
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
    api.executor.run  # noqa: B018
    import server.workflow as wfm
    wfm.time.sleep = lambda s: None                                 # bỏ chờ giữa các lần thử lại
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


def test_sai_tham_so_khong_thu_lai(tmp_path):
    resp = ok_responses()
    resp["download"] = EngineError("link sai", 2)
    c, api, eng = make(tmp_path, resp)
    login_admin(c)
    c.post("/api/jobs", json={"link": "https://b23.tv/abc"}, headers=H)
    api.runner.run_once()
    assert [x[0] for x in eng.calls].count("download") == 1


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
