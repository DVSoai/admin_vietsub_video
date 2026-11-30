"""Prompt dịch: prompt chung (mọi bộ phim) + theo từng bộ phim (prompt, bảng thuật ngữ, bảng tên sai).

- Prompt chung: bảng meta, khoá `prompt_global`.
- Theo bộ phim: file trong thư mục phim (MEDIA_DIR/<bộ phim>), nằm cạnh video để app Subtitle Translator cũng thấy:
  `prompt.txt`, `thuat_ngu.json` ({"terms": [{"src", "vi", "note"}]} — engine tự đọc khi dịch),
  `sua_ten.json` ({"fix": [{"wrong", "right"}]} — node Kiểm tra tự sửa tên sai).
- Node Dịch ghép prompt chung + prompt bộ phim + ghi chú “Yêu cầu sửa” của người duyệt vào một file rồi đưa cho
  `app.cli translate --prompt <đường dẫn>`. Dòng bắt đầu bằng # là ghi chú, không gửi AI."""
from __future__ import annotations

import json
import re
from pathlib import Path

TEMPLATE = """# Prompt mẫu cho phim hoạt hình Trung Quốc thể loại tu tiên / huyền huyễn. Dòng bắt đầu bằng # không gửi cho AI.
Dịch như phụ đề phim: câu ngắn, tự nhiên, người xem đọc kịp; không thêm giải thích hay chú thích.
Tên người, địa danh, tông môn, công pháp, pháp bảo: phiên âm Hán Việt (vd 季白 → Quý Bạch, 青云宗 → Thanh Vân Tông), không dịch nghĩa.
Cảnh giới tu luyện dùng tên quen thuộc: Luyện Khí, Trúc Cơ, Kim Đan, Nguyên Anh, Hóa Thần, Luyện Hư, Hợp Thể, Đại Thừa, Độ Kiếp.
Xưng hô theo quan hệ nhân vật: sư tôn – đồ nhi; sư huynh / sư tỷ / sư đệ / sư muội; kẻ thù, người lạ: ta – ngươi; người trên nói với kẻ dưới: bổn tọa / bổn cung – ngươi; vợ chồng, người yêu: phu quân – nương tử hoặc chàng – nàng.
Giữ đúng sắc thái: kiêu ngạo, khinh thường, hài hước, giận dữ; câu chửi dịch đủ mạnh nhưng không tục.
Từ cảm thán (啊, 哼, 什么) dịch ngắn: “Hả?”, “Hừ!”, “Cái gì?”.
"""


def film_dir(media_dir: Path, series: str) -> Path:
    """Giống nodes._film_dir: MEDIA_DIR/<tên bộ phim đã bỏ ký tự cấm>."""
    name = re.sub(r'[<>:"/\\|?*]+', "_", series.strip())
    if not name or name in (".", ".."):
        raise ValueError("Tên bộ phim không hợp lệ")
    return Path(media_dir) / name


def _read_json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def read_series(media_dir: Path, series: str) -> dict:
    d = film_dir(media_dir, series)
    try:
        prompt = (d / "prompt.txt").read_text(encoding="utf-8-sig")
    except OSError:
        prompt = ""
    terms = [{"src": str(t.get("src") or ""), "vi": str(t.get("vi") or ""), "note": str(t.get("note") or "")}
             for t in _read_json(d / "thuat_ngu.json").get("terms", []) if isinstance(t, dict)]
    fixes = [{"wrong": str(f.get("wrong") or ""), "right": str(f.get("right") or "")}
             for f in _read_json(d / "sua_ten.json").get("fix", []) if isinstance(f, dict)]
    return {"series": series, "dir": str(d), "prompt": prompt, "glossary": terms, "fixes": fixes}


def write_series(media_dir: Path, series: str, prompt: str, glossary: list[dict], fixes: list[dict]) -> dict:
    d = film_dir(media_dir, series)
    d.mkdir(parents=True, exist_ok=True)
    (d / "prompt.txt").write_text(prompt.strip() + ("\n" if prompt.strip() else ""), encoding="utf-8")
    # giữ các khoá khác trong file của app (nếu có), chỉ thay danh sách
    g = _read_json(d / "thuat_ngu.json")
    seen, terms = set(), []
    for t in glossary:
        src, vi = str(t.get("src") or "").strip(), str(t.get("vi") or "").strip()
        if src and vi and src not in seen:
            seen.add(src)
            terms.append({"src": src, "vi": vi, **({"note": str(t["note"]).strip()} if str(t.get("note") or "").strip() else {})})
    g["terms"] = terms
    (d / "thuat_ngu.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    f = _read_json(d / "sua_ten.json")
    f["fix"] = [{"wrong": str(x.get("wrong") or "").strip(), "right": str(x.get("right") or "").strip()}
                for x in fixes if str(x.get("wrong") or "").strip() and str(x.get("right") or "").strip()
                and str(x.get("wrong")).strip() != str(x.get("right")).strip()]
    (d / "sua_ten.json").write_text(json.dumps(f, ensure_ascii=False, indent=1), encoding="utf-8")
    return read_series(media_dir, series)


def has_text(t: str) -> bool:
    return any(l.strip() and not l.lstrip().startswith("#") for l in (t or "").splitlines())


def build(global_prompt: str, series_prompt: str, revise_note: str = "") -> str:
    """Ghép prompt gửi cho engine. Không có gì -> ""."""
    parts = []
    if has_text(global_prompt):
        parts.append(global_prompt.strip())
    if has_text(series_prompt):
        parts.append("# --- riêng cho bộ phim này\n" + series_prompt.strip())
    if (revise_note or "").strip():
        parts.append("Người duyệt yêu cầu sửa bản dịch trước, hãy làm theo:\n" + revise_note.strip())
    return "\n\n".join(parts)
