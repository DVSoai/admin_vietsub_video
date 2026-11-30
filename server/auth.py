"""Đăng nhập tài khoản dashboard: băm mật khẩu scrypt, phiên bằng cookie HttpOnly, khoá tạm khi sai nhiều lần.

Vai trò:
- admin: mọi quyền (quy trình, hook, người dùng, xoá job).
- member: xem, tạo job, duyệt / yêu cầu sửa, bình luận, dừng / chạy lại job.
Lần đầu chạy (chưa có ai) thì trang web yêu cầu tạo tài khoản admin (POST /api/auth/setup)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time

from .db import Database

COOKIE = "vs_session"
SESSION_DAYS = 7
MAX_FAILS, LOCK_SECONDS = 5, 15 * 60
ROLES = ("admin", "member")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
_N, _R, _P = 2 ** 14, 8, 1


class AuthError(Exception):
    def __init__(self, msg: str, status: int = 401):
        super().__init__(msg)
        self.status = status


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return "scrypt${}${}${}${}${}".format(_N, _R, _P, base64.b64encode(salt).decode(), base64.b64encode(h).decode())


def verify_password(pw: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, h = stored.split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt(pw.encode("utf-8"), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                             dklen=len(base64.b64decode(h)))
        return hmac.compare_digest(got, base64.b64decode(h))
    except (ValueError, TypeError):
        return False


def check_password_rules(pw: str):
    if len(pw) < 8:
        raise AuthError("Mật khẩu cần ít nhất 8 ký tự", 400)
    if pw.isdigit() or pw.isalpha():
        raise AuthError("Mật khẩu nên có cả chữ và số", 400)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def public_user(u: dict | None) -> dict | None:
    if not u:
        return None
    out = {k: u.get(k) for k in ("id", "username", "display_name", "role", "active", "telegram_id",
                                 "created_at", "last_login")}
    out["source"] = u.get("source") or "db"
    return out


ENV_LOCKED = "Tài khoản này khai trong file .env — sửa ADMIN_USERNAME / ADMIN_PASSWORD ở .env rồi khởi động lại dashboard"


class Auth:
    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------ người dùng
    def has_users(self) -> bool:
        return bool(self.db.one("SELECT 1 AS x FROM users LIMIT 1"))

    def create_user(self, username: str, password: str, role: str = "member", display_name: str = "",
                    telegram_id: int | None = None) -> dict:
        username = (username or "").strip()
        if not USERNAME_RE.match(username):
            raise AuthError("Tên đăng nhập 3–32 ký tự: chữ, số, dấu . _ -", 400)
        if role not in ROLES:
            raise AuthError("Vai trò không hợp lệ", 400)
        check_password_rules(password)
        if self.db.one("SELECT id FROM users WHERE username=?", (username,)):
            raise AuthError("Tên đăng nhập đã có", 409)
        uid = self.db.insert("users", username=username, display_name=display_name or username,
                             pw_hash=hash_password(password), role=role, active=1, telegram_id=telegram_id,
                             created_at=time.time())
        return public_user(self.db.one("SELECT * FROM users WHERE id=?", (uid,)))

    def sync_env_admin(self, username: str, password: str, display_name: str = "") -> dict:
        """TẠM (sau này bỏ): đảm bảo tài khoản admin khai trong .env có trong database và khớp mật khẩu .env.

        Gọi mỗi lần khởi động. Tài khoản có source='env' nên giao diện không cho đổi mật khẩu / hạ quyền / xoá."""
        if not USERNAME_RE.match(username):
            raise AuthError("ADMIN_USERNAME trong .env: 3–32 ký tự, chỉ chữ, số, dấu . _ -", 400)
        check_password_rules(password)
        with self.db.lock:
            u = self.db.one("SELECT * FROM users WHERE username=?", (username,))
            if not u:
                uid = self.db.insert("users", username=username, display_name=display_name or username,
                                     pw_hash=hash_password(password), role="admin", active=1, source="env",
                                     created_at=time.time())
                return public_user(self.db.one("SELECT * FROM users WHERE id=?", (uid,)))
            cols: dict = {"role": "admin", "active": 1, "source": "env"}
            if display_name:
                cols["display_name"] = display_name
            if not verify_password(password, u["pw_hash"]):
                cols["pw_hash"] = hash_password(password)
                self.db.x("DELETE FROM sessions WHERE user_id=?", (u["id"],))   # đổi mật khẩu .env -> đăng xuất mọi nơi
            self.db.update("users", u["id"], **cols)
            # tài khoản .env cũ (đã đổi sang tên khác) thì trả về thành tài khoản thường
            self.db.x("UPDATE users SET source='db' WHERE source='env' AND id<>?", (u["id"],))
            return public_user(self.db.one("SELECT * FROM users WHERE id=?", (u["id"],)))

    def _guard_env(self, user_id: int):
        u = self.db.one("SELECT source FROM users WHERE id=?", (user_id,))
        if u and u["source"] == "env":
            raise AuthError(ENV_LOCKED, 400)

    def setup_first_admin(self, username: str, password: str, display_name: str = "") -> dict:
        with self.db.lock:                       # chỉ người đầu tiên tạo được, tránh 2 người cùng bấm
            if self.has_users():
                raise AuthError("Đã có tài khoản, hãy đăng nhập", 409)
            return self.create_user(username, password, "admin", display_name)

    def set_password(self, user_id: int, password: str):
        self._guard_env(user_id)
        check_password_rules(password)
        self.db.update("users", user_id, pw_hash=hash_password(password))
        self.db.x("DELETE FROM sessions WHERE user_id=?", (user_id,))     # đăng xuất mọi nơi

    def update_user(self, user_id: int, **cols):
        allowed = {k: v for k, v in cols.items() if k in ("display_name", "role", "active", "telegram_id") and v is not None}
        if "telegram_id" in allowed and not allowed["telegram_id"]:
            allowed["telegram_id"] = None                      # 0 / rỗng = bỏ liên kết
        if "role" in allowed and allowed["role"] not in ROLES:
            raise AuthError("Vai trò không hợp lệ", 400)
        u = self.db.one("SELECT * FROM users WHERE id=?", (user_id,))
        if not u:
            raise AuthError("Không có người dùng này", 404)
        if u["source"] == "env" and (("role" in allowed and allowed["role"] != "admin")
                                     or ("active" in allowed and not allowed["active"])):
            raise AuthError(ENV_LOCKED, 400)
        demote = u["role"] == "admin" and (allowed.get("role", "admin") != "admin" or allowed.get("active", 1) in (0, False))
        if demote and self._admin_count() <= 1:
            raise AuthError("Phải còn ít nhất một admin đang hoạt động", 400)
        if "active" in allowed:
            allowed["active"] = 1 if allowed["active"] else 0
            if not allowed["active"]:
                self.db.x("DELETE FROM sessions WHERE user_id=?", (user_id,))
        self.db.update("users", user_id, **allowed)
        return public_user(self.db.one("SELECT * FROM users WHERE id=?", (user_id,)))

    def delete_user(self, user_id: int):
        u = self.db.one("SELECT * FROM users WHERE id=?", (user_id,))
        if not u:
            raise AuthError("Không có người dùng này", 404)
        self._guard_env(user_id)
        if u["role"] == "admin" and u["active"] and self._admin_count() <= 1:
            raise AuthError("Không xoá được admin cuối cùng", 400)
        self.db.x("DELETE FROM users WHERE id=?", (user_id,))

    def _admin_count(self) -> int:
        return self.db.one("SELECT COUNT(*) AS n FROM users WHERE role='admin' AND active=1")["n"]

    def users(self) -> list[dict]:
        return [public_user(u) for u in self.db.q("SELECT * FROM users ORDER BY id")]

    def by_telegram(self, telegram_id: int) -> dict | None:
        return self.db.one("SELECT * FROM users WHERE telegram_id=? AND active=1", (telegram_id,))

    # ------------------------------------------------------------ đăng nhập
    def _locked(self, key: str) -> bool:
        since = time.time() - LOCK_SECONDS
        rows = self.db.q("SELECT ok FROM login_attempts WHERE key=? AND created_at>? ORDER BY id DESC LIMIT ?",
                         (key, since, MAX_FAILS))
        return len(rows) >= MAX_FAILS and not any(r["ok"] for r in rows)

    def login(self, username: str, password: str, ip: str = "", user_agent: str = "") -> tuple[str, dict]:
        """(token cho cookie, người dùng). Sai -> AuthError (thông báo chung, không lộ tên nào tồn tại)."""
        key = f"{(username or '').strip().lower()}|{ip}"
        if self._locked(key):
            raise AuthError("Sai quá nhiều lần, thử lại sau 15 phút", 429)
        u = self.db.one("SELECT * FROM users WHERE username=?", ((username or "").strip(),))
        ok = bool(u and u["active"] and verify_password(password or "", u["pw_hash"]))
        if not u:
            verify_password(password or "", hash_password("x-timing-pad"))   # giữ thời gian trả lời đều
        self.db.insert("login_attempts", key=key, ok=1 if ok else 0, created_at=time.time())
        if not ok:
            raise AuthError("Sai tên đăng nhập hoặc mật khẩu")
        token = secrets.token_urlsafe(32)
        now = time.time()
        self.db.insert("sessions", token_hash=_token_hash(token), user_id=u["id"], created_at=now,
                       expires_at=now + SESSION_DAYS * 86400, ip=ip, user_agent=(user_agent or "")[:200])
        self.db.update("users", u["id"], last_login=now)
        self.db.x("DELETE FROM sessions WHERE expires_at<?", (now,))
        self.db.x("DELETE FROM login_attempts WHERE created_at<?", (now - 7 * 86400,))
        return token, public_user(u)

    def session_user(self, token: str | None) -> dict | None:
        if not token:
            return None
        row = self.db.one("SELECT u.*, s.expires_at AS s_exp FROM sessions s JOIN users u ON u.id=s.user_id "
                          "WHERE s.token_hash=?", (_token_hash(token),))
        if not row or row["s_exp"] < time.time() or not row["active"]:
            return None
        return public_user(row)

    def logout(self, token: str | None):
        if token:
            self.db.x("DELETE FROM sessions WHERE token_hash=?", (_token_hash(token),))
