"""python -m server — chạy dashboard (mặc định http://127.0.0.1:8787)."""
import uvicorn

from .main import create_app
from .settings import load_settings


def main():
    s = load_settings()
    if s.host not in ("127.0.0.1", "localhost") and not s.cookie_secure:
        print("⚠ Đang mở dashboard ra ngoài máy (HOST=%s) mà chưa có HTTPS. Nên đặt sau reverse proxy HTTPS "
              "và COOKIE_SECURE=1." % s.host)
    print(f"Dashboard: http://{s.host}:{s.port}  ·  engine: {s.engine_dir}")
    uvicorn.run(create_app(s), host=s.host, port=s.port, log_level="info")


if __name__ == "__main__":
    main()
