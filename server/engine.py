"""Gọi engine vietsub_video qua CLI (`python -m app.cli …`) — cách DUY NHẤT dashboard nói chuyện với engine.

Giao thức: docs/ENGINE_CLI.md (bản gốc: vietsub_video/docs/CLI.md). Mỗi lệnh chạy trong tiến trình con riêng:
engine lỗi / hết RAM GPU thì chỉ job đó hỏng, dashboard vẫn chạy."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable

SUPPORTED_PROTOCOL = 1
EXIT_USAGE, EXIT_CONFIG, EXIT_STOPPED = 2, 3, 130


class EngineError(Exception):
    def __init__(self, msg: str, code: int = 1):
        super().__init__(msg)
        self.code = code

    @property
    def retryable(self) -> bool:
        return self.code not in (EXIT_USAGE, EXIT_CONFIG, EXIT_STOPPED)

    @property
    def stopped(self) -> bool:
        return self.code == EXIT_STOPPED


OnRecord = Callable[[dict], None]


class Engine:
    """run(cmd, args, on_record, stop) -> data của dòng `result`; lỗi -> EngineError."""

    def __init__(self, engine_dir: Path, python: str, env: dict | None = None):
        self.engine_dir, self.python = Path(engine_dir), python
        self.env = env or {}

    def available(self) -> tuple[bool, str]:
        cli = self.engine_dir / "app" / "cli.py"
        if not cli.exists():
            return False, f"Không thấy {cli} — đặt ENGINE_DIR trỏ tới repo vietsub_video (nhánh có app/cli.py)"
        return True, ""

    def run(self, cmd: str, args: list[str], on_record: OnRecord | None = None,
            stop: threading.Event | None = None, timeout: float | None = None) -> dict:
        if stop is not None and stop.is_set():
            raise EngineError("Đã tạm dừng", EXIT_STOPPED)
        ok, why = self.available()
        if not ok:
            raise EngineError(why, EXIT_CONFIG)
        on_record = on_record or (lambda r: None)
        stop_file = Path(tempfile.gettempdir()) / f"vietsub_stop_{os.getpid()}_{threading.get_ident()}_{id(args)}"
        stop_file.unlink(missing_ok=True)
        argv = [self.python, "-m", "app.cli", "--stop-file", str(stop_file), cmd, *args]
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", **self.env}
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        proc = subprocess.Popen(argv, cwd=self.engine_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                                creationflags=flags)
        stderr_tail: list[str] = []

        def pump_err():
            for line in proc.stderr:
                stderr_tail.append(line.rstrip())
                del stderr_tail[:-40]

        finished = threading.Event()

        def watch_stop():
            while not finished.is_set() and proc.poll() is None:
                if stop is not None and stop.is_set():
                    stop_file.write_text("stop", encoding="utf-8")
                    # Để trình tải đóng file .part hoặc hoàn tất ghép trước khi thoát.
                    if cmd == "download":
                        return
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    return
                finished.wait(0.5)

        threading.Thread(target=pump_err, daemon=True).start()
        watcher = None
        if stop is not None:
            watcher = threading.Thread(target=watch_stop, daemon=True)
            watcher.start()
        result, error = None, None
        try:
            for line in proc.stdout:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                t = rec.get("type")
                if t == "start" and rec.get("protocol", 1) > SUPPORTED_PROTOCOL:
                    on_record({"type": "log", "msg": f"⚠ Engine dùng giao thức {rec['protocol']} mới hơn dashboard ({SUPPORTED_PROTOCOL})"})
                if t == "result":
                    result = rec.get("data") or {}
                elif t == "error":
                    error = rec
                on_record(rec)
            code = proc.wait(timeout=timeout)
        finally:
            finished.set()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            if watcher is not None:
                watcher.join()
            stop_file.unlink(missing_ok=True)
        if code == 0 and result is not None:
            return result
        if stop is not None and stop.is_set():
            raise EngineError("Đã tạm dừng", EXIT_STOPPED)
        if error:
            raise EngineError(error.get("msg") or "Engine lỗi", int(error.get("code") or code or 1))
        tail = "\n".join(stderr_tail[-8:])
        raise EngineError(f"Engine thoát mã {code} không kèm kết quả" + (f":\n{tail}" if tail else ""), code or 1)


class FakeEngine:
    """Engine giả cho test và chạy thử không cần vietsub_video: trả kết quả định sẵn theo lệnh.

    responses: {cmd: dict | callable(args) -> dict | EngineError}"""

    def __init__(self, responses: dict | None = None):
        self.responses = responses or {}
        self.calls: list[tuple[str, list[str]]] = []

    def available(self):
        return True, ""

    def run(self, cmd, args, on_record=None, stop=None, timeout=None):
        self.calls.append((cmd, list(args)))
        on_record = on_record or (lambda r: None)
        on_record({"type": "log", "msg": f"[giả] {cmd} {' '.join(args)}"})
        on_record({"type": "progress", "pct": 100.0})
        r = self.responses.get(cmd, {})
        if callable(r):
            r = r(args)
        if isinstance(r, Exception):
            raise r
        return r
