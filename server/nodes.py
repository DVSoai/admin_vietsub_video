"""Các loại node của quy trình. Mỗi loại khai báo: nhóm, cổng ra, tham số (để UI sinh form) và hàm chạy.

Thêm loại node mới: viết hàm `run(ctx) -> Result`, đăng ký bằng `register(NodeType(...))`. Xem docs/NODE.md."""
from __future__ import annotations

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
    return Result(output=r, vars={"video": r.get("video", ""), "title": r.get("title", ""), "film_dir": out_dir,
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
    if p.get("prompt"):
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
    r = ctx.engine_run("render", args)
    return Result(output=r, vars={"out": r.get("out", out)})


register(NodeType("engine.render", "Xuất video", "engine", run_render, retries=1, params=[
    Param("out", "File ra", "text", "", help="Để trống: <tên>.vietsub.mp4 (có rồi thì thêm -v2, -v3…)"),
    Param("overwrite", "Ghi đè nếu đã có", "bool", False),
], help="python -m app.cli render — kiểu chữ, che chữ, logo theo tab Xuất video của app"))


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
        ctx.emit("gate.waiting", {"node": ctx.node, "message": render(ctx.params.get("message", ""), ctx.data)})
        return Result(wait=True, output={"waiting": True})
    vars_ = {"revise_note": decision.get("note", "")} if not decision.get("approved") else {}
    return Result(port="approved" if decision.get("approved") else "rejected", output=decision, vars=vars_)


register(NodeType("gate.approve", "Cổng duyệt", "gate", run_gate, ports=["approved", "rejected"], params=[
    Param("title", "Tên cổng", "text", "Duyệt phụ đề"),
    Param("message", "Lời nhắn gửi kèm", "textarea",
          "Job #{job.id} {job.title} chờ duyệt: {vars.report.errors} lỗi, {vars.report.warnings} cảnh báo."),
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
