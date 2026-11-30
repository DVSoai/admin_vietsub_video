"""Các loại node của quy trình. Mỗi loại khai báo: nhóm, cổng ra, tham số (để UI sinh form) và hàm chạy.

Thêm loại node mới: viết hàm `run(ctx) -> Result`, đăng ký bằng `register(NodeType(...))`. Xem docs/NODE.md."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

MAIN = "main"


@dataclass
class Param:
    key: str
    label: str
    kind: str = "text"            # text | number | bool | select | textarea
    default: object = ""
    options: list = field(default_factory=list)
    help: str = ""

    def to_dict(self):
        return {"key": self.key, "label": self.label, "kind": self.kind, "default": self.default,
                "options": self.options, "help": self.help}


@dataclass
class Result:
    port: str = MAIN
    output: dict = field(default_factory=dict)   # hiện ở "Dữ liệu ra" của node
    vars: dict = field(default_factory=dict)     # gộp vào job.vars cho các node sau dùng
    wait: bool = False                           # True = dừng job ở node này (cổng duyệt)


@dataclass
class NodeType:
    type: str
    label: str
    group: str                    # trigger | engine | logic | gate | notify
    run: Callable
    params: list[Param] = field(default_factory=list)
    ports: list[str] | Callable = field(default_factory=lambda: [MAIN])
    inputs: bool = True
    retries: int = 0              # số lần thử lại mặc định khi lỗi có thể thử lại
    help: str = ""

    def out_ports(self, params: dict) -> list[str]:
        return self.ports(params) if callable(self.ports) else list(self.ports)

    def defaults(self) -> dict:
        return {p.key: p.default for p in self.params}

    def to_dict(self, params: dict | None = None):
        return {"type": self.type, "label": self.label, "group": self.group, "inputs": self.inputs,
                "ports": self.out_ports(params or self.defaults()), "dynamic_ports": callable(self.ports),
                "params": [p.to_dict() for p in self.params], "retries": self.retries, "help": self.help}


REGISTRY: dict[str, NodeType] = {}


def register(t: NodeType) -> NodeType:
    REGISTRY[t.type] = t
    return t


# ====================================================================== tiện ích
_TPL = re.compile(r"\{([a-zA-Z_][\w.]*)\}")


def lookup(data: dict, path: str):
    cur = data
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


def render(text: str, data: dict) -> str:
    """'{job.id} lỗi ở {node.name}' -> điền giá trị; chỉ tra cứu đường dẫn, không chạy biểu thức."""
    def sub(m):
        v = lookup(data, m.group(1))
        return m.group(0) if v is None else (", ".join(map(str, v)) if isinstance(v, list) else str(v))
    return _TPL.sub(sub, text or "")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def compare(left, op: str, right: str) -> bool:
    if op == "exists":
        return left not in (None, "", [], {})
    if op == "not_exists":
        return left in (None, "", [], {})
    if op in ("contains", "not_contains"):
        if isinstance(left, (list, tuple)):
            hit = any(str(x).strip().lower() == str(right).strip().lower() for x in left)
        else:
            hit = str(right).lower() in str(left or "").lower()
        return hit if op == "contains" else not hit
    ln, rn = _num(left), _num(right)
    if op in (">", ">=", "<", "<=") and ln is not None and rn is not None:
        return {">": ln > rn, ">=": ln >= rn, "<": ln < rn, "<=": ln <= rn}[op]
    if op in ("==", "!="):
        eq = (ln == rn) if (ln is not None and rn is not None) else str(left) == str(right)
        return eq if op == "==" else not eq
    return False


def _flag(v) -> bool:
    return v in (True, "true", "True", "1", 1, "on", "yes", "có")


# ====================================================================== trigger
def run_trigger(ctx) -> Result:
    j = ctx.job
    return Result(output={"link": j["link"], "labels": j["labels"], "note": j["note"], "source": j["source"]})


register(NodeType("trigger.manual", "Job mới", "trigger", run_trigger, inputs=False,
                  help="Job tạo từ dashboard (nút “Job mới từ link”) hoặc API."))
register(NodeType("trigger.telegram", "Telegram Trigger", "trigger", run_trigger, inputs=False,
                  help="Job tạo từ tin nhắn Telegram có link (chỉ người trong TELEGRAM_CHAT_IDS)."))
register(NodeType("trigger.error", "Error Trigger", "trigger", run_trigger, inputs=False,
                  help="Tự chạy khi bất kỳ node nào lỗi. Dữ liệu: {error.node}, {error.message}."))


# ====================================================================== engine
def _film_dir(ctx) -> str:
    j = ctx.job
    name = re.sub(r'[<>:"/\\|?*]+', "_", j["series"].strip()) if j["series"].strip() else f"job-{j['id']}"
    return str(Path(ctx.settings.media_dir) / name)


def run_download(ctx) -> Result:
    p = ctx.params
    out_dir = p.get("out_dir") or _film_dir(ctx)
    args = [ctx.job["link"], "--out", out_dir, "--quality", p.get("quality") or "Cao nhất có thể"]
    if not _flag(p.get("subs", True)):
        args.append("--no-subs")
    if p.get("cookies"):
        args += ["--cookies", p["cookies"]]
    r = ctx.engine_run("download", args)
    subs = r.get("subs") or []
    video = r.get("video", "")
    cut = ctx.vars.get("cut") or {}
    if cut.get("video") and cut.get("from") == video and Path(cut["video"]).is_file():   # chạy lại từ đầu: giữ bản đã cắt
        ctx.log(f"Dùng bản đã cắt bỏ đoạn {cut.get('spec', '')}: {Path(cut['video']).name}")
        video = cut["video"]
        stem = Path(video).stem
        subs = sorted(str(f) for f in Path(video).parent.glob(stem + ".*.srt"))
    return Result(output=r, vars={"video": video, "title": r.get("title", ""), "film_dir": out_dir,
                                  "subs": subs, "has_zh": any(s.endswith(".zh.srt") for s in subs)})


register(NodeType("engine.download", "Tải video", "engine", run_download, retries=2, params=[
    Param("quality", "Chất lượng", "select", "Cao nhất có thể",
          ["Cao nhất có thể", "Tối đa 720p", "Tối đa 480p", "Chỉ âm thanh (.m4a)"]),
    Param("subs", "Tải phụ đề có sẵn (Bilibili)", "bool", True),
    Param("cookies", "Cookie trình duyệt (Douyin hay cần)", "select", "", ["", "firefox", "edge", "chrome"]),
    Param("out_dir", "Thư mục lưu", "text", "", help="Để trống: MEDIA_DIR/<bộ phim hoặc job-ID>"),
], help="python -m app.cli download"))


def run_translate(ctx) -> Result:
    p, v = ctx.params, ctx.vars
    inp = v.get("video") or v.get("src")
    if not inp:
        raise ValueError("Chưa có video hoặc phụ đề gốc (cần node Tải video chạy trước)")
    args = [inp, "--mode", p.get("mode") or "translate"]
    if _flag(p.get("only_transcribe")):
        args.append("--only-transcribe")
    for key, flag in (("batch", "--batch"), ("threads", "--threads"), ("rpm", "--rpm")):
        if str(p.get(key) or "").strip():
            args += [flag, str(int(float(p[key])))]
    from .prompts import build, read_series
    fdir = Path(v.get("film_dir") or _film_dir(ctx))
    series_prompt = read_series(fdir.parent, fdir.name)["prompt"] if fdir.name else ""
    text = build(ctx.ex.db.meta_get("prompt_global"), series_prompt, v.get("revise_note") or "")
    if text:                                     # prompt của dashboard (chung + bộ phim + ghi chú dịch lại)
        pf = _work_dir(ctx) / "prompt.txt"
        pf.write_text(text, encoding="utf-8")
        args += ["--prompt", str(pf)]
        used = [("chung", ctx.ex.db.meta_get("prompt_global")), ("bộ phim", series_prompt),
                ("ghi chú dịch lại", v.get("revise_note") or "")]
        ctx.log("Prompt dịch: " + ", ".join(n for n, s in used if s.strip()))
    elif p.get("prompt"):
        args += ["--prompt", p["prompt"]]
    if p.get("asr") not in (None, "", "app"):
        args += ["--asr", "" if p["asr"] == "gemini" else p["asr"]]
    note = ctx.vars.get("revise_note")
    if note:
        ctx.log(f"Ghi chú khi dịch lại: {note}")
    r = ctx.engine_run("translate", args)
    return Result(output=r, vars={"src": r.get("src", ""), "vi": r.get("vi", ""), "cues": r.get("cues", 0),
                                  "untranslated": len(r.get("untranslated") or []), "revise_note": ""})


register(NodeType("engine.translate", "Dịch", "engine", run_translate, retries=1, params=[
    Param("mode", "Chế độ", "select", "translate", ["translate", "fix"], help="fix = chỉ dịch lại câu sót"),
    Param("batch", "Câu mỗi lô", "number", 50),
    Param("threads", "Số luồng", "number", ""),
    Param("rpm", "Giới hạn request/phút", "number", ""),
    Param("prompt", "Prompt riêng (tên file trong data/prompts của app)", "text", ""),
    Param("asr", "Nghe giọng khi không có phụ đề", "select", "app", ["app", "gemini"],
          help="app = theo lựa chọn trong app"),
    Param("only_transcribe", "Chỉ nghe giọng, không dịch", "bool", False),
], help="python -m app.cli translate — nghe giọng nếu chưa có .zh.srt rồi dịch"))


def run_check(ctx) -> Result:
    p, v = ctx.params, ctx.vars
    if not v.get("vi"):
        raise ValueError("Chưa có phụ đề đã dịch (cần node Dịch chạy trước)")
    args = [v["vi"], "--limit", str(int(float(p.get("limit") or 200)))]
    if v.get("src"):
        args += ["--src", v["src"]]
    args += ["--fix-names", p.get("fix_names", "auto")]
    if _flag(p.get("apply", True)):
        args.append("--apply")
    r = ctx.engine_run("check", args)
    fixed = sum(int(x.get("n", 1)) for x in r.get("names_fixed") or [])
    summary = {"cues": r.get("cues"), "src_cues": r.get("src_cues"), "count_match": r.get("count_match"),
               "errors": r.get("errors", 0), "warnings": r.get("warnings", 0), "names_fixed": fixed,
               "items": (r.get("items") or [])[:50]}
    ctx.vars.setdefault("check_rounds", 0)
    return Result(output=r, vars={"report": summary, "check_rounds": int(ctx.vars.get("check_rounds") or 0) + 1})


register(NodeType("engine.check", "Kiểm tra", "engine", run_check, params=[
    Param("fix_names", "Bảng tên sai → đúng", "text", "auto", help="auto = <thư mục phim>/sua_ten.json; để trống = tắt"),
    Param("apply", "Tự sửa tên sai vào file", "bool", True),
    Param("limit", "Tối đa câu liệt kê", "number", 200),
], help="python -m app.cli check — báo cáo cho cổng duyệt"))


def _work_dir(ctx) -> Path:
    """Thư mục riêng của job trong thư mục phim: file overrides, ảnh xem thử."""
    base = ctx.vars.get("film_dir") or _film_dir(ctx)
    d = Path(base) / ".vietsub_admin" / f"job-{ctx.job['id']}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _overrides_file(ctx) -> str:
    ov = ctx.vars.get("render_overrides")
    if not ov:
        return ""
    f = _work_dir(ctx) / "overrides.json"
    f.write_text(json.dumps(ov, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(f)


def run_detect_logo(ctx) -> Result:
    """Chuẩn bị cài đặt xuất cho job: lấy mẫu của bộ phim nếu có, không thì dò logo + dùng mặc định của node."""
    p, v = ctx.params, ctx.vars
    if not v.get("video"):
        raise ValueError("Chưa có video (cần node Tải video chạy trước)")
    series = ctx.job.get("series") or ""
    preset = ctx.ex.db.preset(series) if _flag(p.get("use_preset", True)) else None
    ov = json.loads(json.dumps(preset)) if preset else {}
    detect = None
    if not preset or _flag(p.get("redetect")) or "regions" not in ov:
        r = ctx.engine_run("detect-logo", [v["video"]])
        mode = p.get("region_mode") or "blur"
        ov["regions"] = [{"x_pct": g["x_pct"], "y_pct": g["y_pct"], "w_pct": g["w_pct"], "h_pct": g["h_pct"],
                          "mode": mode, "blur": 25, "start": g.get("start", 0), "end": g.get("end", 0), "enabled": True}
                         for g in r.get("regions") or []]
        detect = {"found": len(ov["regions"]), "note": r.get("note", "")}
    if "cover" not in ov and (p.get("cover_mode") or "none") != "none":
        ov["cover"] = {"mode": p.get("cover_mode"), "y_pct": float(p.get("cover_y") or 82), "h_pct": float(p.get("cover_h") or 12),
                       "x_pct": 5, "blur": 30}
    if "logo" not in ov and (p.get("logo_path") or "").strip():
        ov["logo"] = {"path": p["logo_path"].strip(), "pos": p.get("logo_pos") or "tr",
                      "size": int(float(p.get("logo_size") or 12)), "opacity": 90}
    if "logo" not in ov and _flag(p.get("use_default_logo", True)):
        from .logos import default_logo
        d = default_logo(ctx.ex.db)
        if d:
            ov["logo"] = dict(d)
            ctx.log(f"Chèn logo kênh mặc định: {Path(d['path']).name}")
    out = {"from_preset": bool(preset), "series": series, "regions": len(ov.get("regions") or []), **(detect or {})}
    if preset:
        ctx.log(f"Dùng mẫu xuất của bộ phim “{series}”" + (" + dò logo lại" if detect else ""))
    return Result(output=out, vars={"render_overrides": ov, "logo_detect": out})


register(NodeType("engine.detect_logo", "Dò logo", "engine", run_detect_logo, retries=1, params=[
    Param("use_preset", "Dùng mẫu đã lưu của bộ phim (nếu có)", "bool", True,
          help="Tập sau cùng bộ phim dùng lại vùng che / vùng logo / logo đã duyệt ở tập trước"),
    Param("redetect", "Vẫn dò logo lại dù đã có mẫu", "bool", False),
    Param("region_mode", "Xử lý logo cũ", "select", "blur", ["blur", "erase", "box"],
          help="blur = làm mờ · erase = xoá bằng nội suy nền · box = phủ hộp màu"),
    Param("cover_mode", "Che phụ đề gốc", "select", "blur", ["blur", "erase", "box", "none"]),
    Param("cover_y", "Dải phụ đề gốc bắt đầu ở (% chiều cao)", "number", 82),
    Param("cover_h", "Độ cao dải phụ đề gốc (%)", "number", 12),
    Param("use_default_logo", "Chèn logo kênh mặc định (trang Logo kênh)", "bool", True,
          help="Mẫu của bộ phim hoặc ô đường dẫn bên dưới được ưu tiên hơn"),
    Param("logo_path", "Logo riêng cho quy trình này (đường dẫn file .png)", "text", "", help="Để trống = dùng logo kênh mặc định"),
    Param("logo_pos", "Vị trí logo", "select", "tr", ["tr", "tl", "br", "bl"], help="tr = trên phải, tl = trên trái…"),
    Param("logo_size", "Cỡ logo (% chiều ngang)", "number", 12),
], help="python -m app.cli detect-logo — tìm logo/watermark đứng yên ở mép khung; ghi vars.render_overrides"))


def run_preview(ctx) -> Result:
    p, v = ctx.params, ctx.vars
    if not v.get("video"):
        raise ValueError("Chưa có video (cần node Tải video chạy trước)")
    out_dir = _work_dir(ctx) / f"preview-{int(v.get('preview_rev') or 0) + 1}"
    args = [v["video"], "--out", str(out_dir)]
    if v.get("vi"):
        args += ["--sub", v["vi"]]
    ovf = _overrides_file(ctx)
    if ovf:
        args += ["--overrides", ovf]
    if str(p.get("at") or "").strip():
        args += ["--at", str(p["at"]).strip()]
    r = ctx.engine_run("preview", args)
    return Result(output={"frames": len(r.get("frames") or []), "applied": r.get("applied")},
                  vars={"preview": r, "preview_rev": int(v.get("preview_rev") or 0) + 1})


register(NodeType("engine.preview", "Xem thử khung hình", "engine", run_preview, retries=1, params=[
    Param("at", "Chụp ở giây", "text", "", help="vd 30,95 — để trống = 25% và 60% thời lượng"),
], help="python -m app.cli preview — ảnh trước (khung đỏ: logo sẽ làm mờ, khung cam: dải che phụ đề) và ảnh sau"))


def run_render(ctx) -> Result:
    p, v = ctx.params, ctx.vars
    if not v.get("video") or not v.get("vi"):
        raise ValueError("Cần video và phụ đề đã dịch")
    out = p.get("out") or str(Path(v["video"]).with_name(Path(v["video"]).stem + ".vietsub.mp4"))
    if os.path.exists(out) and not _flag(p.get("overwrite")):
        base, n = out[:-4], 2
        while os.path.exists(f"{base}-v{n}.mp4"):
            n += 1
        out = f"{base}-v{n}.mp4"           # không ghi đè bản cũ
    args = [v["video"], v["vi"], "--out", out]
    if v.get("dub_audio"):
        args += ["--audio", v["dub_audio"]]
    if _flag(p.get("overwrite")):
        args.append("--overwrite")
    ovf = _overrides_file(ctx)
    if ovf:
        args += ["--overrides", ovf]
    r = ctx.engine_run("render", args)
    _save_series_preset(ctx)
    return Result(output=r, vars={"out": r.get("out", out)})


def _save_series_preset(ctx):
    series = ctx.job.get("series") or ""
    if ctx.vars.get("render_overrides") and series and _flag(ctx.params.get("save_preset", True)):
        ctx.ex.db.save_preset(series, ctx.vars["render_overrides"], by=f"job #{ctx.job['id']}")
        ctx.log(f"Đã lưu mẫu xuất cho bộ phim “{series}” — tập sau dùng lại")


def run_capcut_pack(ctx) -> Result:
    """Gói kéo vào CapCut (bước cuối người dùng xuất trong CapCut Pro)."""
    p, v = ctx.params, ctx.vars
    if not v.get("video") or not v.get("vi"):
        raise ValueError("Cần video và phụ đề đã dịch")
    out_dir = p.get("out_dir") or str(Path(v["video"]).with_name(Path(v["video"]).stem + "_capcut"))
    args = [v["video"], v["vi"], "--out", out_dir, "--speed", str(float(p.get("speed") or 1.0))]
    if not _flag(p.get("make_video", True)):
        args.append("--no-video")
    else:
        ovf = _overrides_file(ctx)
        if ovf:
            args += ["--overrides", ovf]
    if _flag(p.get("bgm")):
        args.append("--bgm")
    if (p.get("voice") or "capcut") == "vieneu":
        args += ["--voice", (p.get("vieneu_voice") or "auto").strip() or "auto",
                 "--voice-speed", str(float(p.get("voice_speed") or 100) / 100)]
    r = ctx.engine_run("capcut-pack", args)
    _save_series_preset(ctx)
    return Result(output=r, vars={"capcut_dir": r.get("dir", out_dir), "capcut_files": r.get("files", {})})


register(NodeType("engine.capcut_pack", "Gói CapCut", "engine", run_capcut_pack, retries=1, params=[
    Param("speed", "Tốc độ video", "number", 1.0, help="vd 0.8 như hay giảm trong CapCut — phụ đề / giọng / nhạc nền giãn theo"),
    Param("make_video", "Xuất video đã che phụ đề gốc + logo (chưa in phụ đề)", "bool", True),
    Param("bgm", "Nhạc nền bỏ giọng gốc (cần phần tách giọng)", "bool", False),
    Param("voice", "Giọng đọc", "select", "capcut", ["capcut", "vieneu"],
          help="capcut = dùng Text to speech của CapCut Pro · vieneu = tạo sẵn giong_viet.wav"),
    Param("vieneu_voice", "Id giọng VieNeu", "text", "auto", help="auto = giọng mặc định"),
    Param("voice_speed", "Tốc độ giọng VieNeu (%)", "number", 100, help="vd 120 khi video giảm còn 0.8"),
    Param("out_dir", "Thư mục gói", "text", "", help="Để trống: <tên video>_capcut cạnh video"),
    Param("save_preset", "Lưu vùng che / logo đã duyệt làm mẫu bộ phim", "bool", True),
], help="python -m app.cli capcut-pack — phụ đề, video đã che, nhạc nền, giọng đọc + HUONG_DAN.txt để xuất trong CapCut"))


def run_suggest(ctx) -> Result:
    """Gợi ý đăng YouTube: tiêu đề, mô tả, hashtag, chữ + prompt thumbnail, mô-típ, khung hình đẹp đã che chữ gốc."""
    from .engine import EngineError
    p, v = ctx.params, ctx.vars
    if not v.get("vi"):
        raise ValueError("Cần phụ đề đã dịch")
    base = v.get("capcut_dir") or (str(Path(v["video"]).with_name(Path(v["video"]).stem + "_capcut")) if v.get("video")
                                    else str(_work_dir(ctx)))
    out_dir = p.get("out_dir") or str(Path(base) / "goi_y")
    args = [v["vi"], "--out", out_dir]
    n = int(float(p.get("frames") or 0))
    if v.get("video") and n > 0:
        args += ["--video", v["video"], "--frames", str(n)]
        ovf = _overrides_file(ctx)
        if ovf:
            args += ["--overrides", ovf]
    else:
        args.append("--no-frames")
    if not _flag(p.get("use_ai", True)):
        args.append("--no-ai")
    ex = [x.strip() for x in str(p.get("examples") or "").splitlines() if x.strip()]
    if ex:
        args += ["--examples", "|".join(x.replace("|", "/") for x in ex[:10])]
    note = " ".join(filter(None, [str(p.get("note") or "").strip(), ctx.job.get("note") or ""]))
    if note:
        args += ["--note", note[:500]]
    try:
        r = ctx.engine_run("suggest", args)
    except EngineError as e:
        if _flag(p.get("required")) or e.code == 130:
            raise
        ctx.log(f"⚠ Không gợi ý được tiêu đề ({e}) — bỏ qua, job chạy tiếp")
        return Result(output={"error": str(e)[:300]}, vars={"suggest": {"error": str(e)[:300]}})
    titles = r.get("titles") or []
    return Result(output={"titles": len(titles), "frames": len(r.get("frames") or []), "motifs": r.get("motifs") or []},
                  vars={"suggest": r, "suggest_title": titles[0] if titles else "",
                        "suggest_rev": int(v.get("suggest_rev") or 0) + 1})


register(NodeType("engine.suggest", "Tiêu đề & thumbnail", "engine", run_suggest, retries=1, params=[
    Param("frames", "Số khung hình đẹp làm nền thumbnail", "number", 8, help="0 = không chọn khung hình"),
    Param("use_ai", "Nhờ AI viết tiêu đề / mô tả / hashtag / prompt", "bool", True,
          help="Dùng nguồn AI đang bật trong vietsub_video. Tắt = chỉ chọn khung hình"),
    Param("examples", "Tiêu đề cũ của kênh (mỗi dòng một cái)", "textarea", "",
          help="AI bắt chước phong cách đặt tên của kênh"),
    Param("note", "Ghi chú cho AI", "text", "", help="vd: nhấn mạnh sư tôn, gộp tập 1-10. Ghi chú của job cũng được gửi kèm"),
    Param("required", "Lỗi thì dừng job", "bool", False, help="Mặc định lỗi AI chỉ ghi log rồi chạy tiếp"),
    Param("out_dir", "Thư mục ra", "text", "", help="Để trống: <gói CapCut>/goi_y"),
], help="python -m app.cli suggest — 5 tiêu đề, mô tả, hashtag, chữ + prompt thumbnail, mô-típ (sư tôn, hệ thống…), "
        "khung hình đẹp đã che phụ đề gốc"))


register(NodeType("engine.render", "Xuất video", "engine", run_render, retries=1, params=[
    Param("out", "File ra", "text", "", help="Để trống: <tên>.vietsub.mp4 (có rồi thì thêm -v2, -v3…)"),
    Param("overwrite", "Ghi đè nếu đã có", "bool", False),
    Param("save_preset", "Lưu cài đặt đã duyệt làm mẫu của bộ phim", "bool", True),
], help="python -m app.cli render — dùng cài đặt Xuất video của app, ghi đè bằng vùng che / logo đã duyệt của job"))


# ====================================================================== logic
OPS = ["exists", "not_exists", "==", "!=", ">", ">=", "<", "<=", "contains", "not_contains"]


def run_if(ctx) -> Result:
    p = ctx.params
    left = lookup(ctx.data, p.get("field") or "")
    ok = compare(left, p.get("op") or "exists", p.get("value", ""))
    return Result(port="true" if ok else "false", output={"field": p.get("field"), "value": left, "result": ok})


register(NodeType("logic.if", "IF", "logic", run_if, ports=["true", "false"], params=[
    Param("field", "Trường", "text", "vars.has_zh", help="vd vars.report.errors, job.labels, vars.check_rounds"),
    Param("op", "Phép so", "select", "exists", OPS),
    Param("value", "Giá trị", "text", ""),
]))


def _cases(params: dict) -> list[str]:
    return [c.strip() for c in str(params.get("cases") or "").split(",") if c.strip()]


def run_switch(ctx) -> Result:
    p = ctx.params
    left = lookup(ctx.data, p.get("field") or "job.labels")
    for c in _cases(p):
        if compare(left, "contains", c) or str(left) == c:
            return Result(port=c, output={"value": left, "case": c})
    return Result(port="khác", output={"value": left, "case": "khác"})


register(NodeType("logic.switch", "Switch", "logic", run_switch, ports=lambda prm: _cases(prm) + ["khác"], params=[
    Param("field", "Trường", "text", "job.labels"),
    Param("cases", "Các nhánh (cách nhau dấu phẩy)", "text", "lồng tiếng"),
]))


def run_merge(ctx) -> Result:
    return Result()


register(NodeType("logic.merge", "Merge", "logic", run_merge, help="Gộp các nhánh lại một đường"))


# ====================================================================== cổng duyệt
def run_gate(ctx) -> Result:
    decision = ctx.decision            # None lần đầu; {"approved": bool, "note": str, "by": str} khi tiếp tục
    if decision is None:
        extra = {"node": ctx.node, "message": render(ctx.params.get("message", ""), ctx.data)}
        if _flag(ctx.params.get("attach_preview")):
            frames = (ctx.vars.get("preview") or {}).get("frames") or []
            extra["images"] = [x for f in frames[:2] for x in (f.get("before"), f.get("after"))]
        ctx.emit("gate.waiting", extra)
        return Result(wait=True, output={"waiting": True})
    vars_ = {"revise_note": decision.get("note", "")} if not decision.get("approved") else {}
    return Result(port="approved" if decision.get("approved") else "rejected", output=decision, vars=vars_)


register(NodeType("gate.approve", "Cổng duyệt", "gate", run_gate, ports=["approved", "rejected"], params=[
    Param("title", "Tên cổng", "text", "Duyệt phụ đề"),
    Param("message", "Lời nhắn gửi kèm", "textarea",
          "Job #{job.id} {job.title} chờ duyệt: {vars.report.errors} lỗi, {vars.report.warnings} cảnh báo."),
    Param("attach_preview", "Gửi kèm ảnh xem thử (trước / sau) qua Telegram", "bool", False),
], help="Dừng hẳn job tới khi người duyệt bấm Duyệt / Yêu cầu sửa. Không có hạn chờ."))


# ====================================================================== thông báo
def run_telegram(ctx) -> Result:
    text = render(ctx.params.get("text") or "", ctx.data)
    ctx.notify_telegram(text)
    return Result(output={"sent": True, "text": text})


register(NodeType("notify.telegram", "Telegram", "notify", run_telegram, params=[
    Param("text", "Nội dung", "textarea", "Job #{job.id} {job.title}: {job.state}"),
], help="Gửi cho mọi chat trong TELEGRAM_CHAT_IDS"))


def run_webhook(ctx) -> Result:
    url = render(ctx.params.get("url") or "", ctx.data)
    if not url:
        raise ValueError("Chưa nhập URL")
    status = ctx.post_webhook(url, {"job": ctx.job, "vars": ctx.vars, "node": ctx.node.get("id")})
    return Result(output={"url": url, "status": status})


register(NodeType("notify.webhook", "Webhook", "notify", run_webhook, retries=2, params=[
    Param("url", "URL", "text", "http://localhost:5678/webhook/vietsub"),
], help="POST JSON (ký HMAC nếu có WEBHOOK_SECRET) — vd gọi sang n8n"))


def catalog() -> list[dict]:
    return [t.to_dict() for t in REGISTRY.values()]
