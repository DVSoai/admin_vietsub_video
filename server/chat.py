"""Ô chat của job: người dùng gõ yêu cầu bằng lời ("bỏ đoạn từ 10:25", "logo sang góc trái", "câu 15 dịch lại cho hay"),
AI (qua `app.cli ask`, dùng key đã lưu trong engine) đổi thành danh sách việc có cấu trúc. Dashboard CHƯA làm gì cho tới khi
người dùng bấm "Làm" — AI hiểu sai thì chỉ là một đề xuất bị bỏ qua.

Mỗi việc là một dict có "type" thuộc ACTIONS; `clean()` kiểm tra và bỏ việc lạ / thiếu dữ liệu."""
from __future__ import annotations

import json
import re
from pathlib import Path

ACTIONS = {
    "cut": "Cắt bỏ đoạn video. {\"type\":\"cut\",\"remove\":\"10:25-hết\"} (mốc phút:giây; nhiều đoạn cách nhau dấu phẩy; \"hết\" = tới cuối video)",
    "logo": "Đổi logo của kênh chèn vào video. {\"type\":\"logo\",\"logo\":\"<tên file trong danh sách logo> | none\",\"pos\":\"tl|tr|bl|br\",\"size\":12,\"opacity\":90} (chỉ ghi khoá cần đổi; tl=trên trái, tr=trên phải, bl=dưới trái, br=dưới phải; size = % chiều ngang 2–40)",
    "cover": "Đổi dải che phụ đề tiếng Trung gốc. {\"type\":\"cover\",\"mode\":\"blur|box|erase|none\",\"y_pct\":82,\"h_pct\":12} (y_pct = mép trên tính từ đỉnh khung %, h_pct = chiều cao %)",
    "edit_line": "Sửa nội dung một câu phụ đề tiếng Việt. {\"type\":\"edit_line\",\"n\":15,\"text\":\"câu mới\"} — bạn tự viết lại câu (dựa vào câu gốc tiếng Trung) khi người dùng bảo dịch lại / sửa câu đó",
    "fix_name": "Sửa một tên / từ dịch sai trong toàn bộ phụ đề, và ghi nhớ cho cả bộ phim. {\"type\":\"fix_name\",\"wrong\":\"Kỷ Bạch\",\"right\":\"Quý Bạch\"}",
    "glossary": "Ghi nhớ cách dịch cố định một thuật ngữ cho cả bộ phim (áp dụng lần dịch sau). {\"type\":\"glossary\",\"src\":\"季白\",\"vi\":\"Quý Bạch\"}",
    "series_prompt": "Thêm một dòng dặn AI khi dịch bộ phim này (áp dụng lần dịch sau). {\"type\":\"series_prompt\",\"text\":\"Gọi nữ chính là sư tỷ\"}",
    "retranslate": "Dịch lại cả tập theo ghi chú. {\"type\":\"retranslate\",\"note\":\"xưng hô huynh muội\"} — chỉ dùng khi người dùng muốn dịch lại toàn bộ",
    "approve": "Duyệt cổng đang chờ (chỉ khi người dùng nói rõ là duyệt / được rồi / cho chạy tiếp). {\"type\":\"approve\"}",
    "retry": "Chạy lại job đang lỗi / đã dừng từ bước dở. {\"type\":\"retry\"}",
}

SYSTEM = """Bạn là trợ lý của dashboard làm phim vietsub (dịch phim hoạt hình Trung Quốc sang tiếng Việt, che phụ đề gốc,
chèn logo, đóng gói cho CapCut). Người dùng nhắn yêu cầu sửa cho MỘT job; bạn đổi yêu cầu đó thành các việc dashboard làm được.

Các việc làm được (đúng định dạng JSON):
{actions}

Trả lời DUY NHẤT một object JSON, không thêm chữ nào khác:
{{"reply": "<trả lời ngắn bằng tiếng Việt: sẽ làm gì, hoặc hỏi lại nếu chưa rõ, hoặc giải thích nếu không làm được>",
  "actions": [ ...các việc ở trên, đúng thứ tự cần làm... ]}}

Quy tắc:
- Chỉ dùng các việc trong danh sách. Yêu cầu không làm được thì actions = [] và giải thích trong reply.
- Chưa rõ (vd không nói mốc thời gian cần cắt) thì hỏi lại, actions = [].
- Không tự duyệt (approve) nếu người dùng không nói rõ.
- Mốc thời gian trong ngữ cảnh là thời gian của video hiện tại."""


def system_prompt() -> str:
    return SYSTEM.format(actions="\n".join(f"- {k}: {v}" for k, v in ACTIONS.items()))


def _mmss(s) -> str:
    try:
        s = float(s)
    except (TypeError, ValueError):
        return "?"
    return f"{int(s // 60)}:{int(s % 60):02d}"


def _cues(path: str) -> list[dict]:
    """Đọc .srt đơn giản: [{n, start, end, text}]."""
    try:
        raw = Path(path).read_bytes().decode("utf-8-sig", errors="replace").replace("\r", "")
    except (OSError, TypeError):
        return []
    out = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        lines = block.strip().splitlines()
        if len(lines) >= 2 and "-->" in lines[1]:
            a, b = [x.strip() for x in lines[1].split("-->")[:2]]
            out.append({"n": len(out) + 1, "start": a, "end": b.split()[0] if b else b, "text": "\n".join(lines[2:])})
    return out


def write_cues(path: str, cues: list[dict]) -> None:
    text = "\r\n".join(f"{i}\r\n{c['start']} --> {c['end']}\r\n{c['text'].strip()}\r\n" for i, c in enumerate(cues, 1))
    Path(path).write_text(text, encoding="utf-8-sig", newline="")


def context(job: dict, logos: list[dict], history: list[dict], max_lines: int = 400) -> str:
    """Ngữ cảnh gửi AI: trạng thái job, cài đặt xuất, logo có sẵn, phụ đề (gốc | dịch), vài tin nhắn trước."""
    v = job["vars"]
    ov = v.get("render_overrides") or {}
    gate = ""
    if job["state"] == "waiting" and job.get("cursor"):
        gate = f" (đang chờ ở cổng {job['cursor'][0].get('node')})"
    dur = (v.get("preview") or {}).get("duration") or (v.get("cut") or {}).get("new_duration")
    lines = [f"Job #{job['id']}: {job.get('title') or job.get('link')} · bộ phim: {job.get('series') or '(chưa đặt)'}",
             f"Trạng thái: {job['state']}{gate}",
             f"Video dài: {_mmss(dur) if dur else 'chưa rõ'}" + (f" · đã cắt bỏ: {', '.join((v.get('cut') or {}).get('history') or [])}"
                                                                  if v.get("cut") else ""),
             f"Che phụ đề gốc: {json.dumps(ov.get('cover') or {}, ensure_ascii=False)}",
             f"Logo đang dùng: {json.dumps(ov.get('logo') or {}, ensure_ascii=False)}",
             "Logo đã tải lên: " + (", ".join(l["name"] for l in logos) or "(chưa có)")]
    vi, zh = _cues(v.get("vi") or ""), _cues(v.get("src") or "")
    if vi:
        same = len(zh) == len(vi)
        lines.append(f"\nPhụ đề ({len(vi)} câu) — số | bắt đầu | gốc tiếng Trung | tiếng Việt:")
        for c in vi[:max_lines]:
            src = zh[c["n"] - 1]["text"].replace("\n", " ") if same else ""
            lines.append(f"{c['n']} | {c['start'][:8]} | {src} | {c['text'].replace(chr(10), ' ')}")
        if len(vi) > max_lines:
            lines.append(f"… còn {len(vi) - max_lines} câu nữa")
    else:
        lines.append("\nChưa có phụ đề tiếng Việt.")
    if history:
        lines.append("\nTin nhắn trước:")
        lines += [f"{'Người dùng' if h['kind'] == 'chat_user' else 'Trợ lý'}: {h['text'][:400]}" for h in history[-6:]]
    return "\n".join(lines)


def parse(text: str) -> dict:
    """Lấy object JSON trong câu trả lời của AI (có thể bọc ```json)."""
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
    if m:
        t = m.group(1)
    else:
        a, b = t.find("{"), t.rfind("}")
        if a < 0 or b <= a:
            return {"reply": t[:1500], "actions": []}
        t = t[a:b + 1]
    try:
        d = json.loads(t)
    except ValueError:
        return {"reply": text.strip()[:1500], "actions": []}
    if not isinstance(d, dict):
        return {"reply": text.strip()[:1500], "actions": []}
    return {"reply": str(d.get("reply") or "")[:1500], "actions": clean(d.get("actions"))}


def clean(actions) -> list[dict]:
    out = []
    for a in actions if isinstance(actions, list) else []:
        if not isinstance(a, dict) or a.get("type") not in ACTIONS:
            continue
        t = a["type"]
        s = lambda k, n=400: str(a.get(k) or "").strip()[:n]  # noqa: E731
        if t == "cut" and s("remove"):
            out.append({"type": t, "remove": s("remove", 200)})
        elif t == "logo":
            x = {"type": t}
            if s("logo"):
                x["logo"] = s("logo", 120)
            if a.get("pos") in ("tl", "tr", "bl", "br"):
                x["pos"] = a["pos"]
            for k, lo, hi in (("size", 2, 40), ("opacity", 5, 100)):
                try:
                    if a.get(k) is not None:
                        x[k] = int(min(hi, max(lo, float(a[k]))))
                except (TypeError, ValueError):
                    pass
            if len(x) > 1:
                out.append(x)
        elif t == "cover":
            x = {"type": t}
            if a.get("mode") in ("blur", "box", "erase", "none"):
                x["mode"] = a["mode"]
            for k in ("y_pct", "h_pct"):
                try:
                    if a.get(k) is not None:
                        x[k] = round(min(100.0, max(0.0, float(a[k]))), 2)
                except (TypeError, ValueError):
                    pass
            if len(x) > 1:
                out.append(x)
        elif t == "edit_line":
            try:
                n = int(a.get("n"))
            except (TypeError, ValueError):
                continue
            if n >= 1 and s("text", 500):
                out.append({"type": t, "n": n, "text": s("text", 500)})
        elif t == "fix_name" and s("wrong", 80) and s("right", 80) and s("wrong") != s("right"):
            out.append({"type": t, "wrong": s("wrong", 80), "right": s("right", 80)})
        elif t == "glossary" and s("src", 80) and s("vi", 80):
            out.append({"type": t, "src": s("src", 80), "vi": s("vi", 80)})
        elif t == "series_prompt" and s("text", 500):
            out.append({"type": t, "text": s("text", 500)})
        elif t == "retranslate":
            out.append({"type": t, "note": s("note", 800)})
        elif t in ("approve", "retry"):
            out.append({"type": t})
    return out[:12]


def describe(a: dict) -> str:
    """Mô tả ngắn một việc (hiện cho người dùng trước khi bấm Làm)."""
    t = a["type"]
    pos = {"tl": "trên trái", "tr": "trên phải", "bl": "dưới trái", "br": "dưới phải"}
    if t == "cut":
        return f"Cắt bỏ đoạn {a['remove']}"
    if t == "logo":
        bits = []
        if "logo" in a:
            bits.append("bỏ logo" if a["logo"].lower() == "none" else f"dùng logo {a['logo']}")
        if "pos" in a:
            bits.append(f"góc {pos[a['pos']]}")
        if "size" in a:
            bits.append(f"cỡ {a['size']}%")
        if "opacity" in a:
            bits.append(f"độ đậm {a['opacity']}%")
        return "Logo: " + ", ".join(bits)
    if t == "cover":
        mode = {"blur": "làm mờ", "box": "phủ hộp", "erase": "xoá", "none": "không che"}
        return "Dải che phụ đề gốc: " + ", ".join(
            ([mode[a["mode"]]] if "mode" in a else []) + ([f"từ {a['y_pct']}%"] if "y_pct" in a else [])
            + ([f"cao {a['h_pct']}%"] if "h_pct" in a else []))
    if t == "edit_line":
        return f"Sửa câu {a['n']} thành: “{a['text']}”"
    if t == "fix_name":
        return f"Đổi “{a['wrong']}” → “{a['right']}” trong phụ đề (và nhớ cho cả bộ phim)"
    if t == "glossary":
        return f"Nhớ thuật ngữ: {a['src']} → {a['vi']}"
    if t == "series_prompt":
        return f"Thêm vào prompt bộ phim: “{a['text']}”"
    if t == "retranslate":
        return "Dịch lại cả tập" + (f" — ghi chú: {a['note']}" if a.get("note") else "")
    if t == "approve":
        return "Duyệt cổng đang chờ"
    return "Chạy lại job từ bước dở"
