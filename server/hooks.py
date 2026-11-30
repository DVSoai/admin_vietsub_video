"""Hook: "khi sự kiện X xảy ra với job → làm Y" (gửi Telegram / gọi webhook). Ghi lại mỗi lần gửi.

Sự kiện: job.created, job.done, job.failed, job.stopped, gate.waiting, step.failed, step.finished.
Điều kiện (match): {"label": "lồng tiếng", "node_type": "engine.translate", "workflow_id": 1} — bỏ trống = mọi job."""
from __future__ import annotations

import hashlib
import hmac
import json
import threading
import os
import time
import urllib.error
import uuid
import urllib.request

from .db import Database
from .nodes import render

EVENTS = ["job.created", "job.done", "job.failed", "job.stopped", "gate.waiting", "step.failed", "step.finished"]
ACTIONS = ["telegram", "webhook"]
DEFAULT_TEXT = {
    "job.created": "🆕 Job #{job.id} {job.title} đã vào hàng chờ",
    "job.done": "✅ Job #{job.id} {job.title} xong. File: {vars.out}",
    "job.failed": "❌ Job #{job.id} {job.title} lỗi ở {node.name}: {error}",
    "job.stopped": "⏹ Job #{job.id} {job.title} đã dừng",
    "gate.waiting": "⏸ Job #{job.id} {job.title} chờ duyệt ({node.name}): {message}",
    "step.failed": "⚠ Job #{job.id}: bước {node.name} lỗi — {error}",
    "step.finished": "✔ Job #{job.id}: xong bước {node.name}",
}


class Notifier:
    def __init__(self, db: Database, settings, http=None):
        self.db, self.s = db, settings
        self.http = http or _post_json           # thay được trong test
        self.base_url = ""                       # địa chỉ dashboard để chèn link (đặt từ main)

    # ------------------------------------------------------------ gửi
    def telegram(self, text: str, buttons: list[list[dict]] | None = None, chat_ids: list[int] | None = None) -> str:
        if not self.s.telegram_token:
            raise RuntimeError("Chưa cài TELEGRAM_BOT_TOKEN trong .env")
        ids = chat_ids or self.s.telegram_chat_ids
        if not ids:
            raise RuntimeError("Chưa cài TELEGRAM_CHAT_IDS trong .env")
        url = f"https://api.telegram.org/bot{self.s.telegram_token}/sendMessage"
        last = ""
        for cid in ids:
            body = {"chat_id": cid, "text": text[:4000], "disable_web_page_preview": True}
            if buttons:
                body["reply_markup"] = {"inline_keyboard": buttons}
            code, resp = self.http(url, body, {})
            if code >= 300:
                raise RuntimeError(f"Telegram trả {code}: {resp[:200]}")
            last = str(code)
        return last

    def telegram_photos(self, paths: list[str], caption: str = "", chat_ids: list[int] | None = None) -> int:
        """Gửi ảnh (vd ảnh xem thử trước/sau) — mỗi ảnh một tin, chú thích ở ảnh đầu. Trả về số ảnh đã gửi."""
        if not self.s.telegram_token:
            raise RuntimeError("Chưa cài TELEGRAM_BOT_TOKEN trong .env")
        ids = chat_ids or self.s.telegram_chat_ids
        url = f"https://api.telegram.org/bot{self.s.telegram_token}/sendPhoto"
        sent = 0
        for i, p in enumerate(paths):
            try:
                data = open(p, "rb").read()
            except OSError:
                continue
            for cid in ids:
                fields = {"chat_id": str(cid)}
                if i == 0 and caption:
                    fields["caption"] = caption[:1000]
                body, ctype = _multipart(fields, "photo", os.path.basename(p), data)
                code, resp = self.http(url, body, {"Content-Type": ctype})
                if code >= 300:
                    raise RuntimeError(f"Telegram trả {code} khi gửi ảnh: {resp[:200]}")
            sent += 1
        return sent

    def webhook(self, url: str, payload: dict) -> str:
        raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        headers = {"X-Vietsub-Event": payload.get("event", "")}
        if self.s.webhook_secret:
            headers["X-Vietsub-Signature"] = "sha256=" + hmac.new(self.s.webhook_secret.encode(), raw, hashlib.sha256).hexdigest()
        code, resp = self.http(url, raw, headers)
        if code >= 300:
            raise RuntimeError(f"Webhook trả {code}: {resp[:200]}")
        return str(code)

    # ------------------------------------------------------------ phát sự kiện
    def emit(self, event: str, job: dict, extra: dict | None = None, background: bool = True):
        if background:
            threading.Thread(target=self._dispatch, args=(event, job, extra or {}), daemon=True).start()
        else:
            self._dispatch(event, job, extra or {})

    def _dispatch(self, event: str, job: dict, extra: dict):
        hooks = self.db.q("SELECT * FROM hooks WHERE enabled=1 AND event=?", (event,))
        for h in hooks:
            if not self.matches(h.get("match") or {}, job, extra):
                continue
            self.deliver(h, event, job, extra)

    @staticmethod
    def matches(match: dict, job: dict, extra: dict) -> bool:
        lab = (match.get("label") or "").strip().lower()
        if lab and lab not in [x.lower() for x in job.get("labels") or []]:
            return False
        nt = (match.get("node_type") or "").strip()
        if nt and (extra.get("node") or {}).get("type") != nt:
            return False
        wf = match.get("workflow_id")
        if wf not in (None, "", 0) and int(wf) != int(job.get("workflow_id") or 0):
            return False
        return True

    def deliver(self, hook: dict, event: str, job: dict, extra: dict) -> tuple[bool, str]:
        data = {"job": job, "vars": job.get("vars") or {}, "event": event, **extra}
        cfg = hook.get("config") or {}
        ok, status, detail = True, "", ""
        try:
            if hook["action"] == "telegram":
                text = render(cfg.get("text") or DEFAULT_TEXT.get(event, "{event} · job #{job.id}"), data)
                if self.base_url and job.get("id"):
                    text += f"\n{self.base_url}/#/jobs/{job['id']}"
                buttons = None
                if event == "gate.waiting" and cfg.get("buttons", True):
                    node_id = (extra.get("node") or {}).get("id", "")
                    no_text = "✏ Sửa vùng" if extra.get("images") else "✏ Yêu cầu sửa"
                    buttons = [[{"text": "✅ Duyệt", "callback_data": f"ok:{job['id']}:{node_id}"},
                                {"text": no_text, "callback_data": f"no:{job['id']}:{node_id}"}]]
                images = [p for p in (extra.get("images") or []) if p][:4]
                if images:
                    self.telegram_photos(images, cfg.get("photo_caption") or "Ảnh trước (khung đỏ: vùng logo sẽ làm mờ, "
                                         "khung cam: dải che phụ đề gốc) và ảnh sau khi xử lý")
                status = self.telegram(text, buttons)
                detail = text[:300] + (f" (+{len(images)} ảnh)" if images else "")
            elif hook["action"] == "webhook":
                url = render(cfg.get("url") or "", data)
                if not url:
                    raise RuntimeError("Hook chưa có URL")
                status = self.webhook(url, {"event": event, "job": job, **{k: v for k, v in extra.items() if k != "node"},
                                            "node": extra.get("node")})
                detail = url
            else:
                raise RuntimeError(f"Không biết hành động {hook['action']}")
        except Exception as e:  # noqa: BLE001
            ok, status, detail = False, "lỗi", str(e)[:300]
        self.db.insert("hook_deliveries", hook_id=hook["id"], event=event, job_id=job.get("id"), ok=1 if ok else 0,
                       status=status, detail=detail, created_at=time.time())
        if job.get("id"):
            self.db.event(job["id"], "hook", f"hook {event}", f"{hook.get('name') or hook['action']}: "
                          + ("đã gửi" if ok else f"lỗi — {detail}"))
        return ok, detail


def _multipart(fields: dict, file_field: str, filename: str, data: bytes) -> tuple[bytes, str]:
    boundary = "----vietsub" + uuid.uuid4().hex
    nl = bytes([13, 10])                      # CRLF theo chuan multipart/form-data
    out = bytearray()
    for k, v in fields.items():
        out += f'--{boundary}'.encode() + nl
        out += f'Content-Disposition: form-data; name="{k}"'.encode() + nl + nl
        out += str(v).encode("utf-8") + nl
    out += f'--{boundary}'.encode() + nl
    out += f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"'.encode("utf-8") + nl
    out += b"Content-Type: image/jpeg" + nl + nl + data + nl
    out += f'--{boundary}--'.encode() + nl
    return bytes(out), f"multipart/form-data; boundary={boundary}"


def _post_json(url: str, body, headers: dict) -> tuple[int, str]:
    raw = body if isinstance(body, (bytes, bytearray)) else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=raw, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8", **headers})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000).decode("utf-8", "replace")
