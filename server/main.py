"""FastAPI: API cho giao diện web (React, thư mục web/) + phục vụ bản build web/dist.

Chạy: python -m server  (hoặc run.bat). Mặc định chỉ nghe 127.0.0.1:8787."""
from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import nodes as node_mod
from .auth import COOKIE, SESSION_DAYS, Auth, AuthError
from .bot import TelegramBot
from .db import Database
from .engine import Engine, EngineError
from .hooks import ACTIONS, EVENTS, Notifier
from .logos import Logos
from .runner import Runner
from .seed import seed
from .settings import ROOT, Settings, load_settings
from .workflow import Executor, validate

OPEN_STATES = ("queued", "running", "pausing", "waiting", "failed", "stopped")
CLOSED_STATES = ("done", "cancelled")


# ====================================================================== dữ liệu vào
class SetupIn(BaseModel):
    username: str
    password: str
    display_name: str = ""


class LoginIn(BaseModel):
    username: str
    password: str


class PasswordIn(BaseModel):
    old: str = ""
    new: str


class UserIn(BaseModel):
    username: str
    password: str
    role: str = "member"
    display_name: str = ""
    telegram_id: int | None = None


class UserPatch(BaseModel):
    display_name: str | None = None
    role: str | None = None
    active: bool | None = None
    telegram_id: int | None = None


class JobIn(BaseModel):
    link: str = ""
    local_video: str = ""
    title: str = ""
    labels: list[str] = Field(default_factory=list)
    note: str = ""
    series: str = ""
    workflow_id: int | None = None
    episodes: str = ""          # link nhiều tập: "" = tất cả · "3-10" · "1,3,5" · "này" = đúng tập trong link


class DecisionIn(BaseModel):
    note: str = ""


class CommentIn(BaseModel):
    text: str


class WorkflowIn(BaseModel):
    name: str
    description: str = ""
    graph: dict[str, Any]
    active: bool = True


class OverridesIn(BaseModel):
    overrides: dict[str, Any]
    save_preset: bool = False


class PresetIn(BaseModel):
    overrides: dict[str, Any]


class HookIn(BaseModel):
    name: str = ""
    event: str
    match: dict[str, Any] = Field(default_factory=dict)
    action: str
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


class LogoUpload(BaseModel):
    name: str = "logo.png"
    data: str                       # base64 (hoặc data URL) của ảnh


class LogoDefaultIn(BaseModel):
    path: str = ""                  # "" = không chèn logo mặc định
    pos: str = "tr"
    size: float = 12
    opacity: float = 90


class PromptGlobalIn(BaseModel):
    text: str = ""


class PromptSeriesIn(BaseModel):
    prompt: str = ""
    glossary: list[dict[str, Any]] = Field(default_factory=list)
    fixes: list[dict[str, Any]] = Field(default_factory=list)


class ChatIn(BaseModel):
    message: str


class ChatApplyIn(BaseModel):
    id: int


class CutIn(BaseModel):
    remove: str                     # "10:25-hết" / "0-0:05, 10:25-hết"


class LocalVideoIn(BaseModel):
    filename: str


class SocialClipIn(BaseModel):
    start: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    length: float = Field(default=600, ge=1, le=900, allow_inf_nan=False)


class AiKeyIn(BaseModel):
    key: str
    provider: str = "auto"
    check: bool = True


class AiProviderPatch(BaseModel):
    enabled: bool | None = None
    model: str | None = None
    remove: list[int] = Field(default_factory=list)
    remove_all: bool = False


# ====================================================================== ứng dụng
class Api:
    """Giữ các thành phần dùng chung (db, auth, engine, runner…) và các thao tác nghiệp vụ dùng cả từ bot."""

    def __init__(self, settings: Settings, engine=None, http=None, start_threads: bool = True, db_path: str | None = None):
        self.s = settings
        self.db = Database(db_path or settings.db_path)
        self.auth = Auth(self.db)
        self.engine = engine or Engine(settings.engine_dir, settings.engine_python)
        self.notifier = Notifier(self.db, settings, http=http)
        self.notifier.base_url = f"http://{settings.host}:{settings.port}"
        self.executor = Executor(self.db, self.engine, self.notifier, settings)
        self.runner = Runner(self.db, self.executor, settings.workers)
        self.bot = TelegramBot(settings, self)
        seed(self.db, bool(settings.telegram_token and settings.telegram_chat_ids))
        self.env_admin = None
        if settings.admin_username or settings.admin_password:
            if not (settings.admin_username and settings.admin_password):
                raise RuntimeError("Cần đặt cả ADMIN_USERNAME và ADMIN_PASSWORD trong .env (hoặc bỏ trống cả hai)")
            try:
                self.env_admin = self.auth.sync_env_admin(settings.admin_username, settings.admin_password,
                                                          settings.admin_display_name)
            except AuthError as e:
                raise RuntimeError(f"Tài khoản admin trong .env không hợp lệ: {e}") from e
        self._engine_info: tuple[float, dict] | None = None
        self.logos = Logos(settings.data_dir / "logos", self.db)
        if start_threads:
            self.runner.start()
            self.bot.start()

    # ------------------------------------------------------------ job
    def default_workflow_id(self) -> int | None:
        r = self.db.one("SELECT id FROM workflows WHERE active=1 ORDER BY id LIMIT 1")
        return r["id"] if r else None

    def create_job(self, data: JobIn, actor: str, source: str = "dashboard") -> dict:
        link = data.link.strip()
        local = None
        if data.local_video:
            try:
                local = node_mod.local_video_path(self.s.media_dir, data.local_video)
            except (ValueError, OSError) as e:
                raise HTTPException(400, "Không tìm thấy video hợp lệ trong thư mục lưu video") from e
        if not link and local is None:
            raise HTTPException(400, "Thiếu link")
        wf_id = data.workflow_id or self.default_workflow_id()
        if not wf_id or not self.db.one("SELECT id FROM workflows WHERE id=?", (wf_id,)):
            raise HTTPException(400, "Chưa có quy trình nào đang bật")
        labels = [x.strip() for x in data.labels if x.strip()]
        now = time.time()
        jid = self.db.insert("jobs", title=data.title.strip() or (local.stem if local else link[:80]),
                             link=link, labels=labels, note=data.note,
                             series=data.series.strip(), source=source, workflow_id=wf_id, state="queued",
                             vars={"local_video": data.local_video} if local else {},
                             cursor=[], created_at=now, updated_at=now)
        self.db.event(jid, "system", actor, f"tạo job từ {'Telegram' if source == 'telegram' else 'dashboard'}"
                      + (f": “{data.note}”" if data.note else ""))
        job = self.db.job(jid)
        self.notifier.emit("job.created", job)
        self.runner.wake()
        return job

    def create_jobs(self, data: JobIn, actor: str, source: str = "dashboard") -> tuple[list[dict], dict]:
        """Link nhiều tập -> mỗi tập một job (chung tên bộ phim). Link một tập -> một job như cũ."""
        from .episodes import parse
        if data.local_video:
            return [self.create_job(data, actor, source)], {}
        link = data.link.strip()
        if not link:
            raise HTTPException(400, "Thiếu link")
        try:
            info = self.engine.run("episodes", [link], timeout=90) or {}
        except EngineError as e:
            if e.code == 2:
                raise HTTPException(400, f"Link không hợp lệ: {e}")
            info = {}                                   # mạng / Bilibili lỗi: vẫn tạo một job theo link
        except Exception:  # noqa: BLE001  (engine chưa cài đúng: vẫn tạo một job như trước)
            info = {}
        eps = info.get("episodes") or []
        if len(eps) <= 1:
            return [self.create_job(data, actor, source)], info
        try:
            picks = parse(data.episodes, len(eps), int(info.get("current") or 1))
        except ValueError as e:
            raise HTTPException(400, str(e))
        cap = self.s.max_episodes
        if len(picks) > cap:
            raise HTTPException(400, f"Bộ này {len(eps)} tập — mỗi lần tối đa {cap} tập. Chọn khoảng, vd “1-{cap}”, "
                                     f"rồi gửi tiếp “{cap + 1}-{min(len(eps), 2 * cap)}”")
        series = data.series.strip() or str(info.get("title") or "").strip()
        base = data.title.strip() or series or link[:60]
        jobs = []
        for n in picks:
            ep = eps[n - 1]
            jobs.append(self.create_job(JobIn(link=ep["url"], title=f"{base} - Tập {n}", labels=data.labels, note=data.note,
                                              series=series, workflow_id=data.workflow_id), actor, source))
        return jobs, info

    def create_job_from_bot(self, link: str, note: str, telegram_id, name: str) -> tuple[list[dict], dict]:
        from .episodes import split_note
        u = self.auth.by_telegram(telegram_id) if telegram_id else None
        spec, note = split_note(note)
        labels = [x.strip() for x in note.split(",") if x.strip()][:5] if note else []
        return self.create_jobs(JobIn(link=link, note=note, labels=labels, episodes=spec),
                                u["display_name"] if u else name, "telegram")

    def list_jobs_brief(self) -> list[str]:
        rows = self.db.q("SELECT id, title, state FROM jobs WHERE state IN (%s) ORDER BY id DESC LIMIT 15"
                         % ",".join("?" * len(OPEN_STATES)), OPEN_STATES)
        return [f"#{r['id']} [{r['state']}] {r['title']}" for r in rows]

    def decide(self, job_id: int, approved: bool, note: str, user: dict, node_id: str = "") -> dict:
        with self.db.lock:
            job = self.db.job(job_id)
            if not job:
                raise HTTPException(404, "Không có job này")
            if job["state"] != "waiting" or not job["cursor"]:
                raise HTTPException(409, "Job không ở cổng duyệt")
            head = job["cursor"][0]
            if node_id and head.get("node") != node_id:
                raise HTTPException(409, "Cổng duyệt này đã được xử lý")
            head["decision"] = {"approved": approved, "note": note, "by": user["display_name"]}
            self.db.update_job(job_id, cursor=job["cursor"], state="queued")
        self.db.event(job_id, "approve" if approved else "reject", user["display_name"],
                      ("đã duyệt" if approved else "yêu cầu sửa") + (f": {note}" if note else ""))
        self.runner.wake()
        return self.db.job(job_id)

    def log_bot(self, msg: str):
        self.db.meta_set("bot_last_error", f"{time.strftime('%H:%M:%S')} {msg}")

    def engine_info(self, refresh: bool = False) -> dict:
        if self._engine_info and not refresh and time.time() - self._engine_info[0] < 60:
            return self._engine_info[1]
        try:
            info = {"ok": True, **self.engine.run("info", [], timeout=60)}
        except EngineError as e:
            info = {"ok": False, "error": str(e), "code": e.code}
        self._engine_info = (time.time(), info)
        return info


def _pct(v, lo=0.0, hi=100.0) -> float:
    try:
        return round(min(hi, max(lo, float(v))), 2)
    except (TypeError, ValueError):
        raise HTTPException(400, "Toạ độ vùng phải là số (%)")


def clean_overrides(ov: dict) -> dict:
    """Kiểm tra / làm sạch vùng che, vùng logo, logo trước khi lưu (engine cũng kiểm tra lại)."""
    out: dict = {}
    c = ov.get("cover")
    if isinstance(c, dict):
        mode = c.get("mode", "blur")
        if mode not in ("none", "blur", "box", "erase"):
            raise HTTPException(400, "Kiểu che phụ đề gốc không hợp lệ")
        out["cover"] = {"mode": mode, "y_pct": _pct(c.get("y_pct", 82)), "h_pct": _pct(c.get("h_pct", 12)),
                        "x_pct": _pct(c.get("x_pct", 5), 0, 45), "blur": int(_pct(c.get("blur", 30), 1, 100))}
    rs = ov.get("regions")
    if isinstance(rs, list):
        if len(rs) > 12:
            raise HTTPException(400, "Tối đa 12 vùng logo")
        out["regions"] = []
        for r in rs:
            if not isinstance(r, dict):
                continue
            mode = r.get("mode", "blur")
            if mode not in ("blur", "box", "erase"):
                raise HTTPException(400, "Kiểu xử lý vùng logo không hợp lệ")
            out["regions"].append({"x_pct": _pct(r.get("x_pct")), "y_pct": _pct(r.get("y_pct")),
                                   "w_pct": _pct(r.get("w_pct"), 0.5), "h_pct": _pct(r.get("h_pct"), 0.5),
                                   "mode": mode, "blur": int(_pct(r.get("blur", 25), 1, 100)),
                                   "start": max(0.0, float(r.get("start") or 0)), "end": max(0.0, float(r.get("end") or 0)),
                                   "enabled": bool(r.get("enabled", True))})
    lg = ov.get("logo")
    if isinstance(lg, dict):
        path = str(lg.get("path") or "").strip()
        if path and not path.lower().endswith((".png", ".webp", ".jpg", ".jpeg")):
            raise HTTPException(400, "Logo phải là file ảnh .png / .jpg / .webp")
        pos = lg.get("pos", "tr")
        if pos not in ("tl", "tr", "bl", "br", "cover"):
            raise HTTPException(400, "Vị trí logo không hợp lệ")
        out["logo"] = {"path": path, "pos": pos, "size": int(_pct(lg.get("size", 12), 2, 60)),
                       "opacity": int(_pct(lg.get("opacity", 90), 5, 100))}
    if isinstance(ov.get("style"), dict):
        out["style"] = ov["style"]
    return out


def create_app(settings: Settings | None = None, engine=None, http=None, start_threads: bool = True,
               db_path: str | None = None) -> FastAPI:
    s = settings or load_settings()
    api = Api(s, engine=engine, http=http, start_threads=start_threads, db_path=db_path)
    @asynccontextmanager
    async def lifespan(_app):
        yield
        api.runner.stop()
        api.bot.stop()

    app = FastAPI(title="Admin Vietsub", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)
    app.state.api = api

    @app.exception_handler(AuthError)
    async def _auth_err(_req, e: AuthError):
        return JSONResponse({"detail": str(e)}, status_code=e.status)

    # ------------------------------------------------------------ bảo vệ
    @app.middleware("http")
    async def csrf_guard(request: Request, call_next):
        """Cookie SameSite=Strict + bắt buộc header X-Requested-With cho mọi request ghi (chặn CSRF từ trang khác)."""
        if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("x-requested-with") != "vietsub-admin":
                return JSONResponse({"detail": "Thiếu header X-Requested-With"}, status_code=403)
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        return resp

    def current_user(request: Request) -> dict:
        u = api.auth.session_user(request.cookies.get(COOKIE))
        if not u:
            raise HTTPException(401, "Cần đăng nhập")
        return u

    def admin_user(user: dict = Depends(current_user)) -> dict:
        if user["role"] != "admin":
            raise HTTPException(403, "Chỉ admin được làm việc này")
        return user

    def set_cookie(resp: Response, token: str):
        resp.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="strict",
                        secure=s.cookie_secure, path="/")

    # ------------------------------------------------------------ đăng nhập
    @app.get("/api/auth/state")
    def auth_state(request: Request):
        return {"needs_setup": not api.auth.has_users(), "user": api.auth.session_user(request.cookies.get(COOKIE))}

    @app.post("/api/auth/setup")
    def auth_setup(data: SetupIn, request: Request, response: Response):
        if api.env_admin:
            raise HTTPException(409, "Tài khoản admin đặt trong file .env, hãy đăng nhập bằng tài khoản đó")
        api.auth.setup_first_admin(data.username, data.password, data.display_name)
        token, user = api.auth.login(data.username, data.password, request.client.host if request.client else "",
                                     request.headers.get("user-agent", ""))
        set_cookie(response, token)
        return {"user": user}

    @app.post("/api/auth/login")
    def auth_login(data: LoginIn, request: Request, response: Response):
        token, user = api.auth.login(data.username, data.password, request.client.host if request.client else "",
                                     request.headers.get("user-agent", ""))
        set_cookie(response, token)
        return {"user": user}

    @app.post("/api/auth/logout")
    def auth_logout(request: Request, response: Response):
        api.auth.logout(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @app.post("/api/auth/password")
    def auth_password(data: PasswordIn, user: dict = Depends(current_user)):
        full = api.db.one("SELECT * FROM users WHERE id=?", (user["id"],))
        from .auth import verify_password
        if not verify_password(data.old, full["pw_hash"]):
            raise HTTPException(400, "Mật khẩu cũ không đúng")
        api.auth.set_password(user["id"], data.new)
        return {"ok": True, "relogin": True}

    # ------------------------------------------------------------ người dùng (admin)
    @app.get("/api/users")
    def users_list(_: dict = Depends(admin_user)):
        return api.auth.users()

    @app.post("/api/users")
    def users_create(data: UserIn, _: dict = Depends(admin_user)):
        return api.auth.create_user(data.username, data.password, data.role, data.display_name, data.telegram_id)

    @app.patch("/api/users/{uid}")
    def users_patch(uid: int, data: UserPatch, _: dict = Depends(admin_user)):
        return api.auth.update_user(uid, **data.model_dump())

    @app.post("/api/users/{uid}/password")
    def users_password(uid: int, data: PasswordIn, _: dict = Depends(admin_user)):
        api.auth.set_password(uid, data.new)
        return {"ok": True}

    @app.delete("/api/users/{uid}")
    def users_delete(uid: int, me: dict = Depends(admin_user)):
        if uid == me["id"]:
            raise HTTPException(400, "Không tự xoá tài khoản đang dùng")
        api.auth.delete_user(uid)
        return {"ok": True}

    # ------------------------------------------------------------ hệ thống
    @app.get("/api/system")
    def system(refresh: bool = False, _: dict = Depends(current_user)):
        busy = api.db.one("SELECT COUNT(*) AS n FROM jobs WHERE state IN ('running','pausing')")["n"]
        return {
            "engine": api.engine_info(refresh),
            "engine_dir": str(s.engine_dir),
            "media_dir": str(s.media_dir),
            "workers": s.workers,
            "running": busy,
            "telegram": {"configured": bool(s.telegram_token), "chats": len(s.telegram_chat_ids),
                         "bot_running": api.bot.alive, "last_error": api.db.meta_get("bot_last_error")},
            "webhook_signed": bool(s.webhook_secret),
            "admin_from_env": bool(api.env_admin),
        }

    @app.get("/api/node-types")
    def node_types(_: dict = Depends(current_user)):
        return node_mod.catalog()

    @app.get("/api/stats")
    def stats(_: dict = Depends(current_user)):
        rows = api.db.q("SELECT state, COUNT(*) AS n FROM jobs GROUP BY state")
        return {r["state"]: r["n"] for r in rows}

    # ------------------------------------------------------------ job
    def job_view(job: dict, full: bool = False) -> dict:
        wf = api.db.one("SELECT id, name FROM workflows WHERE id=?", (job["workflow_id"],))
        last = api.db.q("SELECT node_id, node_name, node_type, status FROM node_runs WHERE job_id=? ORDER BY id", (job["id"],))
        seen: dict[str, dict] = {}
        for r in last:
            seen[r["node_id"]] = r
        out = {**job, "workflow": wf, "steps": list(seen.values())}
        if job["state"] == "waiting" and job["cursor"]:
            out["gate_node"] = job["cursor"][0].get("node")
        if full:
            out["runs"] = api.db.q("SELECT * FROM node_runs WHERE job_id=? ORDER BY id", (job["id"],))
            out["events"] = api.db.q("SELECT * FROM events WHERE job_id=? ORDER BY id", (job["id"],))
            if wf:
                out["graph"] = api.db.one("SELECT graph FROM workflows WHERE id=?", (wf["id"],))["graph"]
        return out

    def get_job(jid: int) -> dict:
        job = api.db.job(jid)
        if not job:
            raise HTTPException(404, "Không có job này")
        return job

    @app.get("/api/jobs")
    def jobs_list(tab: str = "open", q: str = "", label: str = "", _: dict = Depends(current_user)):
        states = {"open": OPEN_STATES, "waiting": ("waiting",), "closed": CLOSED_STATES, "all": OPEN_STATES + CLOSED_STATES}
        st = states.get(tab, OPEN_STATES)
        sql = "SELECT * FROM jobs WHERE state IN (%s)" % ",".join("?" * len(st))
        args: list = list(st)
        if q:
            sql += " AND (title LIKE ? OR link LIKE ? OR series LIKE ? OR CAST(id AS TEXT)=?)"
            args += [f"%{q}%", f"%{q}%", f"%{q}%", q.lstrip("#")]
        sql += " ORDER BY id DESC LIMIT 300"
        rows = api.db.q(sql, tuple(args))
        if label:
            rows = [r for r in rows if label.lower() in [x.lower() for x in r["labels"]]]
        counts = {k: api.db.one("SELECT COUNT(*) AS n FROM jobs WHERE state IN (%s)" % ",".join("?" * len(v)), v)["n"]
                  for k, v in states.items() if k != "all"}
        return {"jobs": [job_view(r) for r in rows], "counts": counts}

    @app.post("/api/jobs")
    def jobs_create(data: JobIn, user: dict = Depends(current_user)):
        jobs, info = api.create_jobs(data, user["display_name"])
        return {**job_view(jobs[0]), "batch": [j["id"] for j in jobs], "episodes_total": len(info.get("episodes") or []) or 1}

    @app.get("/api/jobs/local-videos")
    def local_videos(_: dict = Depends(current_user)):
        root = api.s.media_dir
        names = []
        if root.is_dir():
            for file in root.iterdir():
                try:
                    node_mod.local_video_path(root, file.name)
                except (ValueError, OSError):
                    continue
                names.append(file.name)
        return sorted(names, key=str.casefold)

    @app.get("/api/jobs/{jid}")
    def jobs_get(jid: int, _: dict = Depends(current_user)):
        return job_view(get_job(jid), full=True)

    @app.get("/api/jobs/{jid}/logs")
    def jobs_logs(jid: int, after: int = 0, limit: int = 500, _: dict = Depends(current_user)):
        get_job(jid)
        return api.db.q("SELECT id, node_id, ts, msg FROM logs WHERE job_id=? AND id>? ORDER BY id LIMIT ?",
                        (jid, after, min(limit, 2000)))

    @app.post("/api/jobs/{jid}/approve")
    def jobs_approve(jid: int, data: DecisionIn, user: dict = Depends(current_user)):
        return job_view(api.decide(jid, True, data.note, user))

    @app.post("/api/jobs/{jid}/reject")
    def jobs_reject(jid: int, data: DecisionIn, user: dict = Depends(current_user)):
        return job_view(api.decide(jid, False, data.note, user))

    @app.post("/api/jobs/{jid}/pause")
    @app.post("/api/jobs/{jid}/stop")
    def jobs_stop(jid: int, user: dict = Depends(current_user)):
        with api.db.lock:
            job = get_job(jid)
            if job["state"] == "pausing":
                return job_view(job)
            if job["state"] == "running":
                api.db.update_job(jid, state="pausing")
                api.executor.request_stop(jid)
            elif job["state"] in ("queued", "waiting"):
                api.db.update_job(jid, state="stopped")
            else:
                raise HTTPException(409, "Job không chạy")
            api.db.event(jid, "system", user["display_name"], "yêu cầu tạm dừng job")
            return job_view(api.db.job(jid))

    @app.post("/api/jobs/{jid}/use-local-video")
    def jobs_use_local_video(jid: int, data: LocalVideoIn, user: dict = Depends(current_user)):
        with api.db.lock:
            job = get_job(jid)
            workflow = api.db.one("SELECT graph FROM workflows WHERE id=?", (job["workflow_id"],))
            current = (job["cursor"] or [{}])[0].get("node")
            nodes = workflow["graph"]["nodes"] if workflow else []
            if job["state"] not in ("failed", "stopped") or not any(
                n["id"] == current and n["type"] == "engine.download" for n in nodes
            ):
                raise HTTPException(409, "Chỉ dùng được khi job lỗi hoặc đã dừng ở bước Tải video")
            try:
                video = node_mod.local_video_path(api.s.media_dir, data.filename)
            except (ValueError, OSError) as e:
                raise HTTPException(400, "Không tìm thấy video hợp lệ trong thư mục lưu video") from e
            variables = {**job["vars"], "local_video": video.relative_to(api.s.media_dir.resolve()).as_posix()}
            api.db.update_job(jid, vars=variables, state="queued", error="", progress=0)
            api.db.event(jid, "system", user["display_name"], f"Dùng video đã tải: {video.name}")
        api.runner.wake()
        return job_view(get_job(jid))

    @app.post("/api/jobs/{jid}/resume")
    @app.post("/api/jobs/{jid}/retry")
    def jobs_retry(jid: int, user: dict = Depends(current_user)):
        with api.db.lock:
            job = get_job(jid)
            if job["state"] not in ("failed", "stopped"):
                raise HTTPException(409, "Chỉ chạy lại job lỗi hoặc đã tạm dừng")
            api.db.update_job(jid, state="queued", error="")
            api.db.event(jid, "system", user["display_name"], "tiếp tục từ bước dở")
        api.runner.wake()
        return job_view(api.db.job(jid))

    @app.post("/api/jobs/{jid}/restart")
    def jobs_restart(jid: int, user: dict = Depends(current_user)):
        job = get_job(jid)
        if job["state"] in ("running", "pausing", "queued"):
            raise HTTPException(409, "Job đang chạy hoặc đang chờ chạy")
        api.db.update_job(jid, state="queued", error="", cursor=[], progress=0)
        api.db.event(jid, "system", user["display_name"], "chạy lại từ đầu (dùng lại file đã có)")
        api.runner.wake()
        return job_view(api.db.job(jid))

    @app.post("/api/jobs/{jid}/close")
    def jobs_close(jid: int, user: dict = Depends(current_user)):
        job = get_job(jid)
        if job["state"] in ("running", "pausing"):
            raise HTTPException(409, "Dừng job trước khi đóng")
        api.db.update_job(jid, state="cancelled", cursor=[])
        api.db.event(jid, "system", user["display_name"], "đóng job")
        return job_view(api.db.job(jid))

    @app.post("/api/jobs/{jid}/comment")
    def jobs_comment(jid: int, data: CommentIn, user: dict = Depends(current_user)):
        get_job(jid)
        text = data.text.strip()
        if not text:
            raise HTTPException(400, "Bình luận trống")
        api.db.event(jid, "comment", user["display_name"], text[:4000])
        return {"ok": True}

    # ------------------------------------------------------------ ảnh xem thử, vùng che / logo của job
    @app.get("/api/jobs/{jid}/preview/{idx}/{kind}")
    def jobs_preview_image(jid: int, idx: int, kind: str, _: dict = Depends(current_user)):
        if kind not in ("raw", "before", "after"):
            raise HTTPException(404, "Không có ảnh này")
        frames = ((get_job(jid)["vars"].get("preview") or {}).get("frames")) or []
        if not 0 <= idx < len(frames):
            raise HTTPException(404, "Không có ảnh này")
        p = Path(str(frames[idx].get(kind) or ""))
        if p.suffix.lower() not in (".jpg", ".jpeg", ".png") or not p.is_file():
            raise HTTPException(404, "Ảnh không còn trên máy")
        return FileResponse(p, headers={"Cache-Control": "no-store"})

    @app.get("/api/jobs/{jid}/suggest/frame/{idx}")
    def jobs_suggest_frame(jid: int, idx: int, _: dict = Depends(current_user)):
        """Khung hình đẹp do node Tiêu đề & thumbnail chọn (chỉ trả file ảnh nằm trong vars của job)."""
        frames = ((get_job(jid)["vars"].get("suggest") or {}).get("frames")) or []
        if not 0 <= idx < len(frames):
            raise HTTPException(404, "Không có ảnh này")
        p = Path(str(frames[idx].get("path") or ""))
        if p.suffix.lower() not in (".jpg", ".jpeg", ".png") or not p.is_file():
            raise HTTPException(404, "Ảnh không còn trên máy")
        return FileResponse(p, headers={"Cache-Control": "no-store"})

    @app.put("/api/jobs/{jid}/overrides")
    def jobs_overrides(jid: int, data: OverridesIn, user: dict = Depends(current_user)):
        job = get_job(jid)
        if job["state"] in ("running", "pausing"):
            raise HTTPException(409, "Job đang chạy, chờ xong bước hiện tại")
        ov = clean_overrides(data.overrides)
        api.db.set_var(jid, render_overrides=ov)
        if data.save_preset and job["series"]:
            api.db.save_preset(job["series"], ov, by=user["display_name"])
        api.db.event(jid, "system", user["display_name"],
                     f"sửa vùng che / logo ({len(ov.get('regions') or [])} vùng logo)")
        return job_view(api.db.job(jid))

    @app.post("/api/jobs/{jid}/preview")
    def jobs_preview_make(jid: int, user: dict = Depends(current_user)):
        """Tạo lại ảnh xem thử ngay (khi đang chờ duyệt khung hình và vừa sửa vùng)."""
        from .nodes import REGISTRY
        from .workflow import Ctx
        job = get_job(jid)
        if job["state"] in ("running", "pausing", "queued"):
            raise HTTPException(409, "Job đang chạy, chờ xong bước hiện tại")
        if not job["vars"].get("video"):
            raise HTTPException(409, "Job chưa có video")
        node = {"id": "preview-tay", "type": "engine.preview", "name": "Xem thử (tạo lại)"}
        try:
            res = REGISTRY["engine.preview"].run(Ctx(api.executor, job, node, {}))
        except EngineError as e:
            raise HTTPException(400 if e.code in (2, 3) else 502, f"Engine lỗi: {e}")
        api.db.set_var(jid, **res.vars)
        api.db.event(jid, "system", user["display_name"], "tạo lại ảnh xem thử")
        return job_view(api.db.job(jid))

    # ------------------------------------------------------------ prompt dịch, thuật ngữ, tên sai
    def series_names() -> list[str]:
        names = {r["series"] for r in api.db.q("SELECT DISTINCT series FROM jobs WHERE series<>''")}
        names |= {r["series"] for r in api.db.q("SELECT series FROM series_presets")}
        return sorted(n for n in names if n.strip())

    @app.get("/api/prompts")
    def prompts_get(_: dict = Depends(current_user)):
        from .prompts import TEMPLATE
        return {"global": api.db.meta_get("prompt_global"), "template": TEMPLATE, "series": series_names()}

    @app.put("/api/prompts/global")
    def prompts_global(data: PromptGlobalIn, user: dict = Depends(admin_user)):
        if len(data.text) > 20000:
            raise HTTPException(400, "Prompt quá dài (tối đa 20.000 ký tự)")
        api.db.meta_set("prompt_global", data.text.strip())
        return {"global": api.db.meta_get("prompt_global")}

    @app.get("/api/prompts/series/{series}")
    def prompts_series(series: str, _: dict = Depends(current_user)):
        from .prompts import read_series
        try:
            return read_series(s.media_dir, series)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.put("/api/prompts/series/{series}")
    def prompts_series_put(series: str, data: PromptSeriesIn, _: dict = Depends(admin_user)):
        from .prompts import write_series
        if len(data.prompt) > 20000 or len(data.glossary) > 2000 or len(data.fixes) > 2000:
            raise HTTPException(400, "Quá dài")
        try:
            return write_series(s.media_dir, series, data.prompt, data.glossary, data.fixes)
        except ValueError as e:
            raise HTTPException(400, str(e))

    # ------------------------------------------------------------ cắt bỏ đoạn không phải nội dung phim
    RERUN_FROM = ("engine.detect_logo", "engine.preview", "engine.capcut_pack", "engine.render")

    @app.post("/api/jobs/{jid}/social-clip")
    def jobs_social_clip(jid: int, data: SocialClipIn, user: dict = Depends(current_user)):
        job = get_job(jid)
        if job["state"] in ("running", "pausing", "queued") or not job["vars"].get("out"):
            raise HTTPException(409, "Đợi job xuất MP4 xong rồi tạo clip")
        output = node_mod.job_work_dir(job, api.s).resolve() / f"tiktok-{uuid.uuid4().hex}.mp4"
        node = {"type": "engine.social_clip", "name": "Tạo clip TikTok"}
        try:
            args = node_mod.social_clip_args(job, output, data.length, data.start)
            result = api.engine.run("social-clip", args, timeout=3600)
        except (EngineError, ValueError) as e:
            api.notifier.emit("step.failed", job, {"node": node, "error": str(e)})
            raise HTTPException(400, f"Không tạo được clip: {e}") from e
        if data.start is not None:
            result["choices"] = (job["vars"].get("social_clip") or {}).get("choices", [])
        api.db.set_var(jid, social_clip=result)
        api.db.event(jid, "system", user["display_name"], "Đã xuất clip TikTok")
        api.notifier.emit("step.finished", api.db.job(jid), {"node": node})
        return result

    @app.get("/api/jobs/{jid}/social-clip")
    def jobs_social_clip_file(jid: int, download: bool = False, _: dict = Depends(current_user)):
        job = get_job(jid)
        path = Path((job["vars"].get("social_clip") or {}).get("path") or "").resolve()
        if path.parent != node_mod.job_work_dir(job, api.s).resolve() or not path.is_file():
            raise HTTPException(404, "Chưa có clip TikTok")
        return FileResponse(path, media_type="video/mp4", filename=f"job-{jid}-tiktok.mp4" if download else None,
                            headers={"Cache-Control": "no-store"})

    @app.post("/api/jobs/{jid}/cut")
    def jobs_cut(jid: int, data: CutIn, user: dict = Depends(current_user)):
        """Bỏ đoạn (vd giới thiệu phim khác ở cuối): engine ra <tên>_cat.mp4 + phụ đề dời giờ, job dùng bản mới.
        Đang chờ duyệt -> tạo lại ảnh xem thử; đã xong / lỗi / dừng -> chạy lại từ bước Dò logo."""
        from .nodes import REGISTRY
        from .workflow import Ctx
        job = get_job(jid)
        if job["state"] in ("running", "pausing", "queued"):
            raise HTTPException(409, "Job đang chạy — bấm Dừng hoặc đợi tới cổng duyệt rồi cắt")
        v = job["vars"]
        video = v.get("video") or ""
        if not video:
            raise HTTPException(409, "Job chưa có video")
        spec = data.remove.strip()
        if not spec:
            raise HTTPException(400, "Nhập đoạn cần bỏ, vd 10:25-hết")
        srts = [s for s in (v.get("src"), v.get("vi")) if s and Path(s).is_file()]
        args = [video, "--remove", spec] + [x for s in srts for x in ("--srt", s)]
        api.db.event(jid, "system", user["display_name"], f"cắt bỏ đoạn {spec}")
        try:
            r = api.engine.run("cut", args, timeout=3600)
        except EngineError as e:
            raise HTTPException(400 if e.code in (2, 3) else 502, f"Không cắt được: {e}")
        subs = r.get("subs") or {}
        prev = v.get("cut") or {}
        new = {"video": r["video"],
               "cut": {"from": prev.get("from") or video, "video": r["video"], "spec": spec,
                       "removed": r.get("removed"), "duration": r.get("duration"), "new_duration": r.get("new_duration"),
                       "history": (prev.get("history") or []) + [spec]}}
        for k in ("src", "vi"):
            if v.get(k) in subs:
                new[k] = subs[v[k]]
        api.db.set_var(jid, **new)
        job = api.db.job(jid)
        msg = "đã cắt"
        if job["state"] == "waiting" and v.get("preview"):
            node = {"id": "preview-tay", "type": "engine.preview", "name": "Xem thử (sau khi cắt)"}
            try:
                res = REGISTRY["engine.preview"].run(Ctx(api.executor, job, node, {}))
                api.db.set_var(jid, **res.vars)
                msg = "đã cắt, tạo lại ảnh xem thử"
            except EngineError as e:
                msg = f"đã cắt nhưng chưa tạo lại được ảnh xem thử: {e}"
        elif job["state"] in ("done", "failed", "stopped", "cancelled"):
            wf = api.db.one("SELECT * FROM workflows WHERE id=?", (job["workflow_id"],))
            nodes = (wf or {}).get("graph", {}).get("nodes") or []
            start = next((n for t in RERUN_FROM for n in nodes if n.get("type") == t), None)
            if start:
                api.db.update_job(jid, state="queued", error="", cursor=[{"node": start["id"]}], progress=0)
                api.runner.wake()
                msg = f"đã cắt, chạy lại từ bước “{start.get('name') or start['type']}”"
        api.db.event(jid, "system", user["display_name"], msg)
        return {**job_view(api.db.job(jid)), "cut_message": msg}

    # ------------------------------------------------------------ ô chat của job: nói yêu cầu, AI đề xuất, bấm Làm
    def rerun_from(jid: int, types: tuple[str, ...]) -> str:
        """Job đã xong / lỗi / dừng: xếp hàng chạy lại từ node đầu tiên thuộc `types`. Trả tên bước ("" = không chạy lại)."""
        job = api.db.job(jid)
        if job["state"] not in ("done", "failed", "stopped", "cancelled"):
            return ""
        wf = api.db.one("SELECT * FROM workflows WHERE id=?", (job["workflow_id"],))
        nodes = (wf or {}).get("graph", {}).get("nodes") or []
        start = next((n for t in types for n in nodes if n.get("type") == t), None)
        if not start:
            return ""
        api.db.update_job(jid, state="queued", error="", cursor=[{"node": start["id"]}], progress=0)
        api.runner.wake()
        return start.get("name") or start["type"]

    def gate_rejects_to_translate(job: dict) -> bool:
        """Cổng đang chờ có nhánh “rejected” quay về node Dịch (cổng duyệt phụ đề)."""
        if job["state"] != "waiting" or not job["cursor"]:
            return False
        wf = api.db.one("SELECT * FROM workflows WHERE id=?", (job["workflow_id"],))
        g = (wf or {}).get("graph") or {}
        types = {n["id"]: n.get("type") for n in g.get("nodes") or []}
        head = job["cursor"][0].get("node")
        return any(e.get("from") == head and e.get("port") == "rejected" and types.get(e.get("to")) == "engine.translate"
                   for e in g.get("edges") or [])

    @app.post("/api/jobs/{jid}/chat")
    def jobs_chat(jid: int, data: ChatIn, user: dict = Depends(current_user)):
        from . import chat as chat_mod
        job = get_job(jid)
        msg = data.message.strip()
        if not msg:
            raise HTTPException(400, "Tin nhắn trống")
        history = api.db.q("SELECT kind, text FROM events WHERE job_id=? AND kind IN ('chat_user','chat_ai') ORDER BY id",
                           (jid,))
        api.db.event(jid, "chat_user", user["display_name"], msg[:2000])
        work = s.data_dir / "chat"
        work.mkdir(parents=True, exist_ok=True)
        sf, uf = work / f"job{jid}_system.txt", work / f"job{jid}_user.txt"
        sf.write_text(chat_mod.system_prompt(), encoding="utf-8")
        uf.write_text(chat_mod.context(job, api.logos.list(), history) + "\n\nYÊU CẦU MỚI CỦA NGƯỜI DÙNG:\n" + msg,
                      encoding="utf-8")
        try:
            r = api.engine.run("ask", ["--system-file", str(sf), "--user-file", str(uf)], timeout=300)
        except EngineError as e:
            api.db.event(jid, "chat_ai", "AI", f"Không hỏi được AI: {e}")
            raise HTTPException(400 if e.code in (2, 3) else 502, f"Không hỏi được AI: {e}")
        plan = chat_mod.parse(r.get("text") or "")
        plan["steps"] = [chat_mod.describe(a) for a in plan["actions"]]
        plan["id"] = int(time.time() * 1000)
        api.db.set_var(jid, chat_pending=plan if plan["actions"] else None)
        text = plan["reply"] or ("Đề xuất: " + "; ".join(plan["steps"]) if plan["steps"] else "(AI không trả lời)")
        api.db.event(jid, "chat_ai", "AI", text)
        return {**plan, "provider": r.get("provider", "")}

    @app.post("/api/jobs/{jid}/chat/apply")
    def jobs_chat_apply(jid: int, data: ChatApplyIn, user: dict = Depends(current_user)):
        from . import chat as chat_mod
        from .prompts import read_series, write_series
        job = get_job(jid)
        plan = job["vars"].get("chat_pending") or {}
        if not plan or plan.get("id") != data.id:
            raise HTTPException(409, "Đề xuất này đã làm hoặc đã cũ — nhắn lại yêu cầu")
        api.db.set_var(jid, chat_pending=None)
        done, failed = [], []
        need_preview = need_pack = False
        for a in plan["actions"]:
            job = api.db.job(jid)
            v = job["vars"]
            t = a["type"]
            try:
                if t in ("cut", "logo", "cover", "edit_line", "fix_name", "approve", "retry") and job["state"] in ("running", "pausing", "queued"):
                    raise HTTPException(409, "job đang chạy — bấm Dừng hoặc đợi tới cổng duyệt")
                if t == "cut":
                    jobs_cut(jid, CutIn(remove=a["remove"]), user)
                elif t in ("logo", "cover"):
                    ov = dict(v.get("render_overrides") or {})
                    if t == "logo":
                        lg = dict(ov.get("logo") or {"path": "", "pos": "tr", "size": 12, "opacity": 90})
                        if "logo" in a:
                            if a["logo"].lower() == "none":
                                lg["path"] = ""
                            else:
                                f = api.logos.file(a["logo"]) or next(
                                    (api.logos.file(l["name"]) for l in api.logos.list() if a["logo"].lower() in l["name"].lower()), None)
                                if not f:
                                    raise HTTPException(400, f"không có logo “{a['logo']}” — tải lên ở trang Logo kênh")
                                lg["path"] = str(f.resolve())
                        elif not lg.get("path") and api.logos.default():
                            lg["path"] = api.logos.default()["path"]
                        for k in ("pos", "size", "opacity"):
                            if k in a:
                                lg[k] = a[k]
                        ov["logo"] = lg
                    else:
                        cv = {"mode": "blur", "y_pct": 82, "h_pct": 12, "x_pct": 5, "blur": 30, **(ov.get("cover") or {})}
                        cv.update({k: a[k] for k in ("mode", "y_pct", "h_pct") if k in a})
                        ov["cover"] = cv
                    jobs_overrides(jid, OverridesIn(overrides=ov, save_preset=bool(job["series"])), user)
                    need_preview = True
                elif t == "edit_line":
                    cues = chat_mod._cues(v.get("vi") or "")
                    if not 1 <= a["n"] <= len(cues):
                        raise HTTPException(400, f"không có câu số {a['n']}")
                    cues[a["n"] - 1]["text"] = a["text"]
                    chat_mod.write_cues(v["vi"], cues)
                    need_preview = need_pack = True
                elif t == "fix_name":
                    n = 0
                    if v.get("vi"):
                        cues = chat_mod._cues(v["vi"])
                        for c in cues:
                            n += c["text"].count(a["wrong"])
                            c["text"] = c["text"].replace(a["wrong"], a["right"])
                        chat_mod.write_cues(v["vi"], cues)
                    if job["series"]:
                        sd = read_series(s.media_dir, job["series"])
                        fixes = [f for f in sd["fixes"] if f["wrong"] != a["wrong"]] + [{"wrong": a["wrong"], "right": a["right"]}]
                        write_series(s.media_dir, job["series"], sd["prompt"], sd["glossary"], fixes)
                    a["result"] = f"sửa {n} chỗ"
                    need_preview = need_pack = n > 0 or need_pack
                elif t in ("glossary", "series_prompt"):
                    if not job["series"]:
                        raise HTTPException(400, "job chưa có tên bộ phim")
                    sd = read_series(s.media_dir, job["series"])
                    if t == "glossary":
                        gl = [g for g in sd["glossary"] if g["src"] != a["src"]] + [{"src": a["src"], "vi": a["vi"]}]
                        write_series(s.media_dir, job["series"], sd["prompt"], gl, sd["fixes"])
                    else:
                        write_series(s.media_dir, job["series"], (sd["prompt"].rstrip() + "\n" + a["text"]).strip(),
                                     sd["glossary"], sd["fixes"])
                elif t == "retranslate":
                    if gate_rejects_to_translate(job):
                        api.decide(jid, False, a.get("note") or "", user)
                    else:
                        if job["state"] in ("running", "pausing", "queued", "waiting"):
                            raise HTTPException(409, "chỉ dịch lại được khi job chờ ở cổng duyệt phụ đề, hoặc đã xong / lỗi / dừng")
                        api.db.set_var(jid, revise_note=a.get("note") or "")
                        if not rerun_from(jid, ("engine.translate",)):
                            raise HTTPException(409, "quy trình không có bước Dịch")
                elif t == "approve":
                    api.decide(jid, True, "duyệt qua ô chat", user)
                elif t == "retry":
                    jobs_retry(jid, user)
                done.append(chat_mod.describe(a) + (f" ({a['result']})" if a.get("result") else ""))
            except HTTPException as e:
                failed.append(f"{chat_mod.describe(a)}: {e.detail}")
        job = api.db.job(jid)
        if need_preview and job["state"] == "waiting" and job["vars"].get("preview"):
            try:
                jobs_preview_make(jid, user)
            except HTTPException as e:
                failed.append(f"Tạo lại ảnh xem thử: {e.detail}")
        elif (need_pack or need_preview) and job["state"] in ("done", "failed", "stopped", "cancelled"):
            types = ("engine.preview", "engine.capcut_pack", "engine.render") if need_preview else ("engine.capcut_pack", "engine.render")
            step = rerun_from(jid, types)
            if step:
                done.append(f"Chạy lại từ bước “{step}”")
        text = ("Đã làm: " + "; ".join(done) if done else "") + (" · Không làm được: " + "; ".join(failed) if failed else "")
        api.db.event(jid, "chat_done", user["display_name"], text or "Không có gì để làm")
        return {**job_view(api.db.job(jid)), "done": done, "failed": failed}

    @app.post("/api/jobs/{jid}/chat/dismiss")
    def jobs_chat_dismiss(jid: int, user: dict = Depends(current_user)):
        get_job(jid)
        api.db.set_var(jid, chat_pending=None)
        return {"ok": True}

    # ------------------------------------------------------------ mẫu xuất theo bộ phim
    @app.get("/api/series-presets")
    def presets_list(_: dict = Depends(current_user)):
        return api.db.q("SELECT * FROM series_presets ORDER BY updated_at DESC")

    @app.put("/api/series-presets/{series}")
    def presets_put(series: str, data: PresetIn, user: dict = Depends(admin_user)):
        api.db.save_preset(series, clean_overrides(data.overrides), by=user["display_name"])
        return api.db.one("SELECT * FROM series_presets WHERE series=?", (series.strip(),))

    @app.delete("/api/series-presets/{series}")
    def presets_delete(series: str, _: dict = Depends(admin_user)):
        api.db.x("DELETE FROM series_presets WHERE series=?", (series.strip(),))
        return {"ok": True}

    @app.delete("/api/jobs/{jid}")
    def jobs_delete(jid: int, _: dict = Depends(admin_user)):
        job = get_job(jid)
        if job["state"] in ("running", "pausing"):
            raise HTTPException(409, "Dừng job trước khi xoá")
        for t in ("node_runs", "logs", "events"):
            api.db.x(f"DELETE FROM {t} WHERE job_id=?", (jid,))
        api.db.x("DELETE FROM jobs WHERE id=?", (jid,))
        return {"ok": True, "note": "Chỉ xoá trong dashboard, file video/phụ đề vẫn giữ nguyên"}

    # ------------------------------------------------------------ logo kênh
    def logos_view() -> dict:
        return {"logos": api.logos.list(), "default": api.logos.default()}

    @app.get("/api/logos")
    def logos_list(_: dict = Depends(current_user)):
        return logos_view()

    @app.get("/api/logos/file/{name}")
    def logos_file(name: str, _: dict = Depends(current_user)):
        p = api.logos.file(name)
        if not p:
            raise HTTPException(404, "Không có logo này")
        return FileResponse(p, headers={"Cache-Control": "no-store"})

    @app.post("/api/logos")
    def logos_upload(data: LogoUpload, _: dict = Depends(admin_user)):
        try:
            saved = api.logos.save(data.name, data.data)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {**logos_view(), "saved": saved}

    @app.delete("/api/logos/{name}")
    def logos_delete(name: str, _: dict = Depends(admin_user)):
        try:
            api.logos.delete(name)
        except FileNotFoundError:
            raise HTTPException(404, "Không có logo này")
        return logos_view()

    @app.put("/api/logos/default")
    def logos_default(data: LogoDefaultIn, _: dict = Depends(admin_user)):
        try:
            api.logos.set_default(data.model_dump() if data.path else None)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return logos_view()

    # ------------------------------------------------------------ key AI (lưu trong settings.json của engine)
    def ai_cmd(cmd: str, args: list[str], timeout: float = 60) -> dict:
        try:
            res = api.engine.run(cmd, args, timeout=timeout)
        except EngineError as e:
            raise HTTPException(400 if e.code in (2, 3) else 502, str(e))
        api._engine_info = None          # trang Cài đặt / job thấy key mới ngay
        return res

    @app.get("/api/ai-keys")
    def ai_keys(_: dict = Depends(current_user)):
        return ai_cmd("ai-keys", [], 60)

    @app.post("/api/ai-keys")
    def ai_key_add(data: AiKeyIn, _: dict = Depends(admin_user)):
        key = data.key.strip()
        if not key or any(c.isspace() for c in key):
            raise HTTPException(400, "Dán đúng một key (không có dấu cách / xuống dòng)")
        args = [key, "--provider", data.provider or "auto"] + ([] if data.check else ["--no-check"])
        return ai_cmd("ai-key-add", args, 180)

    @app.patch("/api/ai-keys/{provider}")
    def ai_key_patch(provider: str, data: AiProviderPatch, _: dict = Depends(admin_user)):
        args = [provider]
        if data.enabled is not None:
            args.append("--enable" if data.enabled else "--disable")
        if data.model is not None:
            args += ["--model", data.model]
        for n in data.remove:
            args += ["--remove", str(int(n))]
        if data.remove_all:
            args.append("--remove-all")
        return ai_cmd("ai-key-set", args, 60)

    @app.post("/api/ai-keys/test")
    def ai_key_test(provider: str = "", _: dict = Depends(admin_user)):
        return ai_cmd("ai-key-test", [provider] if provider else [], 600)

    # ------------------------------------------------------------ quy trình
    @app.get("/api/workflows")
    def wf_list(_: dict = Depends(current_user)):
        rows = api.db.q("SELECT id, name, description, active, graph, updated_at FROM workflows ORDER BY id")
        for r in rows:
            r["nodes"] = len(r["graph"].get("nodes", []))
            r.pop("graph")
            r["jobs"] = api.db.one("SELECT COUNT(*) AS n FROM jobs WHERE workflow_id=?", (r["id"],))["n"]
        return rows

    @app.get("/api/workflows/{wid}")
    def wf_get(wid: int, _: dict = Depends(current_user)):
        r = api.db.one("SELECT * FROM workflows WHERE id=?", (wid,))
        if not r:
            raise HTTPException(404, "Không có quy trình này")
        r["problems"] = validate(r["graph"])
        return r

    def check_graph(graph: dict):
        problems = validate(graph)
        if problems:
            raise HTTPException(400, "; ".join(problems))

    @app.post("/api/workflows")
    def wf_create(data: WorkflowIn, _: dict = Depends(admin_user)):
        check_graph(data.graph)
        now = time.time()
        wid = api.db.insert("workflows", name=data.name.strip() or "Quy trình mới", description=data.description,
                            graph=data.graph, active=1 if data.active else 0, created_at=now, updated_at=now)
        return wf_get(wid)

    @app.put("/api/workflows/{wid}")
    def wf_update(wid: int, data: WorkflowIn, _: dict = Depends(admin_user)):
        if not api.db.one("SELECT id FROM workflows WHERE id=?", (wid,)):
            raise HTTPException(404, "Không có quy trình này")
        check_graph(data.graph)
        api.db.update("workflows", wid, name=data.name.strip() or "Quy trình", description=data.description,
                      graph=data.graph, active=1 if data.active else 0, updated_at=time.time())
        return wf_get(wid)

    @app.delete("/api/workflows/{wid}")
    def wf_delete(wid: int, _: dict = Depends(admin_user)):
        n = api.db.one("SELECT COUNT(*) AS n FROM jobs WHERE workflow_id=? AND state IN ('queued','running','pausing','waiting','stopped')", (wid,))["n"]
        if n:
            raise HTTPException(409, f"Còn {n} job đang dùng quy trình này")
        api.db.x("DELETE FROM workflows WHERE id=?", (wid,))
        return {"ok": True}

    # ------------------------------------------------------------ hook (admin)
    def check_hook(data: HookIn):
        if data.event not in EVENTS:
            raise HTTPException(400, f"Sự kiện phải là một trong: {', '.join(EVENTS)}")
        if data.action not in ACTIONS:
            raise HTTPException(400, f"Hành động phải là một trong: {', '.join(ACTIONS)}")
        if data.action == "webhook" and not str(data.config.get("url", "")).startswith(("http://", "https://")):
            raise HTTPException(400, "Webhook cần URL http(s)://")

    @app.get("/api/hooks")
    def hooks_list(_: dict = Depends(current_user)):
        rows = api.db.q("SELECT * FROM hooks ORDER BY id")
        for r in rows:
            r["last"] = api.db.one("SELECT ok, status, detail, created_at FROM hook_deliveries WHERE hook_id=? ORDER BY id DESC LIMIT 1",
                                   (r["id"],))
        return {"hooks": rows, "events": EVENTS, "actions": ACTIONS}

    @app.post("/api/hooks")
    def hooks_create(data: HookIn, _: dict = Depends(admin_user)):
        check_hook(data)
        hid = api.db.insert("hooks", name=data.name, event=data.event, match=data.match, action=data.action,
                            config=data.config, enabled=1 if data.enabled else 0, created_at=time.time())
        return api.db.one("SELECT * FROM hooks WHERE id=?", (hid,))

    @app.put("/api/hooks/{hid}")
    def hooks_update(hid: int, data: HookIn, _: dict = Depends(admin_user)):
        if not api.db.one("SELECT id FROM hooks WHERE id=?", (hid,)):
            raise HTTPException(404, "Không có hook này")
        check_hook(data)
        api.db.update("hooks", hid, name=data.name, event=data.event, match=data.match, action=data.action,
                      config=data.config, enabled=1 if data.enabled else 0)
        return api.db.one("SELECT * FROM hooks WHERE id=?", (hid,))

    @app.delete("/api/hooks/{hid}")
    def hooks_delete(hid: int, _: dict = Depends(admin_user)):
        api.db.x("DELETE FROM hooks WHERE id=?", (hid,))
        return {"ok": True}

    @app.post("/api/hooks/{hid}/test")
    def hooks_test(hid: int, _: dict = Depends(admin_user)):
        h = api.db.one("SELECT * FROM hooks WHERE id=?", (hid,))
        if not h:
            raise HTTPException(404, "Không có hook này")
        fake = {"id": 0, "title": "Job thử", "labels": [], "state": "waiting", "vars": {"out": "thu.vietsub.mp4"},
                "workflow_id": 0}
        ok, detail = api.notifier.deliver(h, h["event"], fake, {"node": {"id": "test", "name": "Gửi thử"},
                                                                 "error": "lỗi thử", "message": "tin nhắn thử"})
        return {"ok": ok, "detail": detail}

    @app.get("/api/hook-deliveries")
    def deliveries(limit: int = 50, _: dict = Depends(current_user)):
        return api.db.q("SELECT d.*, h.name AS hook_name FROM hook_deliveries d LEFT JOIN hooks h ON h.id=d.hook_id "
                        "ORDER BY d.id DESC LIMIT ?", (min(limit, 500),))

    # ------------------------------------------------------------ giao diện (web/dist)
    dist = ROOT / "web" / "dist"
    if (dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Không có API này")
        f = (dist / path).resolve()
        if path and f.is_file() and dist.resolve() in f.parents:
            return FileResponse(f)
        index = dist / "index.html"
        if index.exists():
            return FileResponse(index)
        return JSONResponse({"detail": "Chưa build giao diện: cd web && npm install && npm run build"}, status_code=503)

    return app
