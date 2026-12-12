"""Hàng chờ job: luồng nền lấy job 'queued' theo thứ tự và chạy bằng Executor.

WORKERS=1 (mặc định) vì một máy một GPU: TTS / NVENC chạy song song sẽ tranh nhau."""
from __future__ import annotations

import threading
import time
import traceback

from .db import Database
from .workflow import Executor


class Runner:
    def __init__(self, db: Database, executor: Executor, workers: int = 1):
        self.db, self.ex, self.workers = db, executor, max(1, workers)
        self.cv = threading.Condition()
        self.alive = False
        self.threads: list[threading.Thread] = []

    def recover(self):
        """Dashboard tắt khi job đang chạy -> đánh dấu lỗi để người dùng bấm Chạy lại (tiếp từ node dở)."""
        for j in self.db.q("SELECT id FROM jobs WHERE state='running'"):
            self.db.update_job(j["id"], state="failed", error="Dashboard bị tắt khi job đang chạy — bấm Chạy lại để tiếp tục")
            self.db.event(j["id"], "system", "hệ thống", "Dashboard khởi động lại, job đang chạy dở bị dừng")

        for j in self.db.q("SELECT id FROM jobs WHERE state='pausing'"):
            self.db.x("UPDATE node_runs SET status='stopped', finished_at=? WHERE job_id=? AND status='running'",
                      (time.time(), j["id"]))
            self.db.update_job(j["id"], state="stopped")
            self.db.event(j["id"], "system", "hệ thống", "Job đã tạm dừng sau khi dashboard khởi động lại")

    def start(self):
        self.recover()
        self.alive = True
        for i in range(self.workers):
            t = threading.Thread(target=self._loop, name=f"runner-{i}", daemon=True)
            t.start()
            self.threads.append(t)

    def stop(self):
        self.alive = False
        with self.cv:
            self.cv.notify_all()

    def wake(self):
        with self.cv:
            self.cv.notify_all()

    def _claim(self) -> int | None:
        with self.db.lock:
            row = self.db.one("SELECT id FROM jobs WHERE state='queued' ORDER BY updated_at, id LIMIT 1")
            if not row:
                return None
            self.ex.stop_event(row["id"]).clear()
            self.db.update_job(row["id"], state="running", error="")
            return row["id"]

    def _loop(self):
        while self.alive:
            jid = self._claim()
            if jid is None:
                with self.cv:
                    self.cv.wait(timeout=2)
                continue
            try:
                self.ex.run(jid)
            except Exception as e:  # noqa: BLE001  (lỗi của chính dashboard: ghi lại, không chết luồng)
                self.db.update_job(jid, state="failed", error=f"Lỗi dashboard: {e}")
                self.db.log(jid, traceback.format_exc())

    def run_once(self) -> bool:
        """Chạy đồng bộ một job trong hàng chờ (dùng cho test). True nếu có job để chạy."""
        jid = self._claim()
        if jid is None:
            return False
        self.ex.run(jid)
        return True
