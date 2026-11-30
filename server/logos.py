"""Logo kênh: ảnh tải lên từ dashboard, lưu ở <DATA_DIR>/logos, và logo mặc định chèn vào mọi job.

Engine đọc logo theo đường dẫn tuyệt đối (cùng máy với dashboard), qua `--overrides` → {"logo": {path, pos, size, opacity}}.
Logo mặc định nằm trong bảng meta (khoá `default_logo`); mẫu của bộ phim hoặc tham số node Dò logo được ưu tiên hơn."""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
POS = ("tl", "tr", "bl", "br")
_MAGIC = ((b"\x89PNG\r\n\x1a\n", ".png"), (b"\xff\xd8\xff", ".jpg"))


def kind(data: bytes) -> str:
    """Đuôi file theo nội dung thật (không tin tên file). Không phải ảnh png/jpg/webp -> ""."""
    for sig, ext in _MAGIC:
        if data.startswith(sig):
            return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ""


def safe_stem(name: str) -> str:
    stem = Path(name or "logo").stem
    stem = re.sub(r"[^\w\- ]+", "", stem, flags=re.UNICODE).strip().replace(" ", "_")
    return (stem or "logo")[:60]


class Logos:
    def __init__(self, folder: Path, db):
        self.dir, self.db = Path(folder), db

    def list(self) -> list[dict]:
        if not self.dir.is_dir():
            return []
        out = []
        for p in sorted(self.dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                out.append({"name": p.name, "path": str(p.resolve()), "kb": round(p.stat().st_size / 1024, 1)})
        return out

    def file(self, name: str) -> Path | None:
        p = (self.dir / Path(name).name)
        return p if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else None

    def save(self, name: str, data_b64: str) -> dict:
        raw = data_b64.split(",", 1)[1] if data_b64.startswith("data:") else data_b64
        try:
            data = base64.b64decode(raw, validate=True)
        except ValueError:
            raise ValueError("Dữ liệu ảnh hỏng")
        if len(data) > MAX_BYTES:
            raise ValueError("Ảnh logo tối đa 5MB")
        ext = kind(data)
        if not ext:
            raise ValueError("Logo phải là ảnh .png / .jpg / .webp (nên dùng PNG nền trong suốt)")
        self.dir.mkdir(parents=True, exist_ok=True)
        stem, p = safe_stem(name), None
        for i in range(1, 1000):
            p = self.dir / (f"{stem}{ext}" if i == 1 else f"{stem}_{i}{ext}")
            if not p.exists():
                break
        p.write_bytes(data)
        return {"name": p.name, "path": str(p.resolve()), "kb": round(len(data) / 1024, 1)}

    def delete(self, name: str) -> None:
        p = self.file(name)
        if not p:
            raise FileNotFoundError(name)
        d = self.default()
        if d and Path(d["path"]).resolve() == p.resolve():
            self.set_default(None)
        p.unlink()

    # ---- logo mặc định cho mọi job
    def default(self) -> dict | None:
        try:
            d = json.loads(self.db.meta_get("default_logo") or "null")
        except ValueError:
            return None
        if not isinstance(d, dict) or not d.get("path"):
            return None
        return d

    def set_default(self, cfg: dict | None) -> dict | None:
        if not cfg or not cfg.get("path"):
            self.db.meta_set("default_logo", "null")
            return None
        if cfg.get("pos") not in POS:
            raise ValueError("Vị trí logo không hợp lệ")
        p = self.file(Path(str(cfg["path"])).name)
        if not p or p.resolve() != Path(str(cfg["path"])).resolve():
            raise ValueError("Chọn một logo đã tải lên")
        d = {"path": str(p.resolve()), "pos": cfg["pos"], "size": int(min(60, max(2, float(cfg.get("size") or 12)))),
             "opacity": int(min(100, max(5, float(cfg.get("opacity") or 90))))}
        self.db.meta_set("default_logo", json.dumps(d, ensure_ascii=False))
        return d

    def default_for_job(self) -> dict | None:
        """Logo mặc định nếu file còn trên máy."""
        d = self.default()
        return d if d and Path(d["path"]).is_file() else None


def default_logo(db) -> dict | None:
    """Logo mặc định đã lưu (dùng trong node Dò logo, không cần biết thư mục logos)."""
    return Logos(Path("."), db).default_for_job()
