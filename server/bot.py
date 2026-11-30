"""Bot Telegram (tuỳ chọn, chỉ chạy khi có TELEGRAM_BOT_TOKEN): nhận link → tạo job; bấm nút → duyệt.

An toàn:
- Chỉ nhận tin từ chat có ID trong TELEGRAM_CHAT_IDS (ID dạng số, không dùng username vì đổi được).
- Bấm Duyệt / Yêu cầu sửa phải là người đã liên kết Telegram ID với một tài khoản dashboard
  (trang Người dùng → Telegram ID). Người khác trong nhóm bấm cũng không duyệt được."""
from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.request

from fastapi import HTTPException

LINK_RE = re.compile(r"https?://\S+")


class TelegramBot:
    def __init__(self, settings, api, http_get=None):
        self.s, self.api = settings, api          # api: đối tượng có create_job / decide / list_jobs / auth
        self.http_get = http_get or _get_json
        self.offset = 0
        self.alive = False

    def start(self):
        if not self.s.telegram_token or not self.s.telegram_chat_ids:
            return False
        self.alive = True
        threading.Thread(target=self._loop, name="telegram-bot", daemon=True).start()
        return True

    def stop(self):
        self.alive = False

    def _call(self, method: str, **params):
        url = f"https://api.telegram.org/bot{self.s.telegram_token}/{method}"
        return self.http_get(url, params)

    def _loop(self):
        while self.alive:
            try:
                r = self._call("getUpdates", offset=self.offset, timeout=25, allowed_updates=json.dumps(["message", "callback_query"]))
            except Exception:  # noqa: BLE001  (mất mạng: thử lại sau)
                threading.Event().wait(5)
                continue
            for u in (r or {}).get("result", []):
                self.offset = max(self.offset, u["update_id"] + 1)
                try:
                    self.handle(u)
                except Exception as e:  # noqa: BLE001
                    self.api.log_bot(f"Bot Telegram lỗi khi xử lý tin: {e}")

    def reply(self, chat_id: int, text: str):
        try:
            self._call("sendMessage", chat_id=chat_id, text=text[:4000])
        except Exception:  # noqa: BLE001
            pass

    def handle(self, u: dict):
        if "callback_query" in u:
            return self._on_button(u["callback_query"])
        msg = u.get("message") or {}
        chat = (msg.get("chat") or {}).get("id")
        if chat not in self.s.telegram_chat_ids:
            return                                   # người lạ: im lặng
        text = (msg.get("text") or "").strip()
        if text.startswith("/start") or text.startswith("/help"):
            return self.reply(chat, "Gửi link Bilibili / Douyin (kèm ghi chú nếu muốn) để tạo job.\n/jobs: job đang mở")
        if text.startswith("/jobs"):
            rows = self.api.list_jobs_brief()
            return self.reply(chat, "\n".join(rows) or "Không có job nào đang mở")
        m = LINK_RE.search(text)
        if not m:
            return self.reply(chat, "Không thấy link trong tin nhắn.")
        note = (text[:m.start()] + text[m.end():]).strip()
        sender = (msg.get("from") or {})
        try:
            jobs, info = self.api.create_job_from_bot(m.group(0), note, sender.get("id"), sender.get("first_name") or "Telegram")
        except HTTPException as e:
            return self.reply(chat, f"Không tạo được job: {e.detail}")
        if len(jobs) == 1:
            return self.reply(chat, f"Đã nhận job #{jobs[0]['id']}: {jobs[0]['title']} — đang vào hàng chờ.")
        total = len(info.get("episodes") or [])
        self.reply(chat, f"Đã nhận “{jobs[0]['series']}”: {len(jobs)}/{total} tập → job #{jobs[0]['id']}–#{jobs[-1]['id']}, "
                         "chạy lần lượt. Chỉ muốn vài tập thì gửi kèm vd “tập 1-10”.")

    def _on_button(self, cq: dict):
        data = cq.get("data") or ""
        tid = (cq.get("from") or {}).get("id")
        chat = ((cq.get("message") or {}).get("chat") or {}).get("id")
        try:
            self._call("answerCallbackQuery", callback_query_id=cq.get("id"))
        except Exception:  # noqa: BLE001
            pass
        if chat not in self.s.telegram_chat_ids:
            return
        m = re.match(r"^(ok|no):(\d+):([\w-]*)$", data)
        if not m:
            return
        user = self.api.auth.by_telegram(tid) if tid else None
        if not user:
            return self.reply(chat, "Tài khoản Telegram này chưa liên kết với tài khoản dashboard nào (admin vào trang Người dùng để thêm Telegram ID).")
        try:
            self.api.decide(int(m.group(2)), m.group(1) == "ok", "", user, node_id=m.group(3))
            self.reply(chat, f"Job #{m.group(2)}: {'đã duyệt' if m.group(1) == 'ok' else 'đã yêu cầu sửa'} ({user['display_name']}).")
        except Exception as e:  # noqa: BLE001
            self.reply(chat, f"Không thực hiện được: {e}")


def _get_json(url: str, params: dict) -> dict:
    data = json.dumps(params).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode("utf-8") or "{}")
