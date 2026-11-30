"""Cấu hình dashboard: đọc từ biến môi trường và file .env cạnh repo (không bao giờ commit .env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


@dataclass
class Settings:
    engine_dir: Path                 # thư mục repo vietsub_video (có app/cli.py)
    engine_python: str               # python dùng để chạy engine
    data_dir: Path                   # db, file tạm của dashboard
    media_dir: Path                  # nơi lưu video/phụ đề của các job
    host: str = "127.0.0.1"
    port: int = 8787
    workers: int = 1                 # số job chạy song song (1 GPU thì để 1)
    max_episodes: int = 100          # một link nhiều tập: tối đa bấy nhiêu job một lần
    cookie_secure: bool = False      # True khi chạy sau HTTPS (cookie chỉ gửi qua https)
    telegram_token: str = ""
    telegram_chat_ids: list[int] = field(default_factory=list)   # allowlist theo user/chat ID dạng số
    webhook_secret: str = ""         # ký HMAC cho hook gọi webhook
    admin_username: str = ""         # TẠM: tài khoản admin khai trong .env (sau này chuyển hẳn sang lưu trên server)
    admin_password: str = ""
    admin_display_name: str = ""

    @property
    def db_path(self) -> Path:
        return self.data_dir / "dashboard.db"


def default_engine_python(engine_dir: Path) -> str:
    """Python chạy engine khi .env không ghi ENGINE_PYTHON: venv riêng của engine nếu có, không thì `python` trên PATH.

    Không dùng python của .venv dashboard vì nó không có thư viện của engine (requests, PySide6…)."""
    for sub in (".venv", "venv", "env"):
        exe = engine_dir / sub / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if exe.exists():
            return str(exe)
    return "python" if os.name == "nt" else "python3"


def load_settings(env: dict[str, str] | None = None) -> Settings:
    e = {**_load_env_file(ROOT / ".env"), **os.environ, **(env or {})}
    engine_dir = Path(e.get("ENGINE_DIR") or (ROOT.parent / "vs" / "vietsub_video"))
    data_dir = Path(e.get("DATA_DIR") or (ROOT / "data"))
    media_dir = Path(e.get("MEDIA_DIR") or (Path.home() / "Videos" / "vietsub_jobs"))
    chats = [int(x) for x in (e.get("TELEGRAM_CHAT_IDS") or "").replace(";", ",").split(",") if x.strip().lstrip("-").isdigit()]
    return Settings(
        engine_dir=engine_dir,
        engine_python=(e.get("ENGINE_PYTHON") or "").strip() or default_engine_python(engine_dir),
        data_dir=data_dir,
        media_dir=media_dir,
        host=e.get("HOST", "127.0.0.1"),
        port=int(e.get("PORT", "8787")),
        workers=max(1, int(e.get("WORKERS", "1"))),
        max_episodes=max(1, int(e.get("MAX_EPISODES", "100"))),
        cookie_secure=e.get("COOKIE_SECURE", "0") in ("1", "true", "yes"),
        telegram_token=e.get("TELEGRAM_BOT_TOKEN", ""),
        telegram_chat_ids=chats,
        webhook_secret=e.get("WEBHOOK_SECRET", ""),
        admin_username=(e.get("ADMIN_USERNAME") or "").strip(),
        admin_password=e.get("ADMIN_PASSWORD") or "",
        admin_display_name=(e.get("ADMIN_DISPLAY_NAME") or "").strip(),
    )
