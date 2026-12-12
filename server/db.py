"""SQLite: job (issue), lượt chạy node, log, hoạt động, quy trình, hook. Một file data/dashboard.db.

Mọi truy cập đi qua Database (khoá chung) để dùng an toàn từ nhiều luồng (API + runner + bot)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS workflows (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  graph TEXT NOT NULL,                 -- JSON {nodes:[...], edges:[...]}
  active INTEGER NOT NULL DEFAULT 1,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  link TEXT NOT NULL DEFAULT '',
  labels TEXT NOT NULL DEFAULT '[]',
  note TEXT NOT NULL DEFAULT '',
  series TEXT NOT NULL DEFAULT '',     -- thư mục bộ phim (dùng chung glossary, sửa tên giữa các tập)
  source TEXT NOT NULL DEFAULT 'dashboard',
  workflow_id INTEGER,
  state TEXT NOT NULL DEFAULT 'queued',-- queued|running|pausing|waiting|failed|stopped|done|cancelled
  vars TEXT NOT NULL DEFAULT '{}',     -- dữ liệu job: video, src, vi, report, out...
  cursor TEXT NOT NULL DEFAULT '[]',   -- node đang chờ chạy (để chạy tiếp sau cổng duyệt / chạy lại)
  progress REAL NOT NULL DEFAULT 0,
  current_node TEXT NOT NULL DEFAULT '',
  error TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS node_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL,
  node_id TEXT NOT NULL,
  node_type TEXT NOT NULL,
  node_name TEXT NOT NULL,
  status TEXT NOT NULL,                -- running|done|waiting|failed|stopped|skipped
  port TEXT NOT NULL DEFAULT '',
  output TEXT NOT NULL DEFAULT '{}',
  error TEXT NOT NULL DEFAULT '',
  attempt INTEGER NOT NULL DEFAULT 1,
  started_at REAL NOT NULL,
  finished_at REAL
);
CREATE INDEX IF NOT EXISTS ix_node_runs_job ON node_runs(job_id);
CREATE TABLE IF NOT EXISTS logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL,
  node_id TEXT NOT NULL DEFAULT '',
  ts REAL NOT NULL,
  msg TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_logs_job ON logs(job_id, id);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL,
  kind TEXT NOT NULL,                  -- system|comment|approve|reject|hook
  actor TEXT NOT NULL,
  text TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_events_job ON events(job_id, id);
CREATE TABLE IF NOT EXISTS hooks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL DEFAULT '',
  event TEXT NOT NULL,                 -- job.created|job.done|job.failed|gate.waiting|step.failed|step.finished
  match TEXT NOT NULL DEFAULT '{}',    -- {"label": "...", "node_type": "...", "workflow_id": 1}
  action TEXT NOT NULL,                -- telegram|webhook
  config TEXT NOT NULL DEFAULT '{}',
  enabled INTEGER NOT NULL DEFAULT 1,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS hook_deliveries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  hook_id INTEGER NOT NULL,
  event TEXT NOT NULL,
  job_id INTEGER,
  ok INTEGER NOT NULL,
  status TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  display_name TEXT NOT NULL DEFAULT '',
  pw_hash TEXT NOT NULL,               -- scrypt$n$r$p$salt$hash
  role TEXT NOT NULL DEFAULT 'member', -- admin|member
  active INTEGER NOT NULL DEFAULT 1,
  telegram_id INTEGER,                 -- để duyệt bằng nút trên Telegram
  created_at REAL NOT NULL,
  last_login REAL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,         -- sha256 của token trong cookie (không lưu token thật)
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL,
  ip TEXT NOT NULL DEFAULT '',
  user_agent TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS login_attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL,                   -- username|ip
  ok INTEGER NOT NULL,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_login_attempts ON login_attempts(key, created_at);
CREATE TABLE IF NOT EXISTS series_presets (
  series TEXT PRIMARY KEY COLLATE NOCASE,  -- tên bộ phim (= jobs.series)
  overrides TEXT NOT NULL DEFAULT '{}',    -- cover / regions / logo / style cho app.cli --overrides
  updated_at REAL NOT NULL,
  updated_by TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
"""

JSON_COLS = {"labels", "vars", "cursor", "graph", "output", "match", "config", "overrides"}


def _row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS & d.keys():
        try:
            d[k] = json.loads(d[k])
        except (TypeError, ValueError):
            pass
    return d


def _dump(v):
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.lock = threading.RLock()
        with self.lock:
            self.conn.executescript(SCHEMA)
            self._migrate()
            self.conn.commit()

    def _migrate(self):
        """Thêm cột mới vào database cũ (không xoá dữ liệu)."""
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(users)").fetchall()}
        if "source" not in cols:     # 'db' = tạo trên dashboard · 'env' = khai trong .env
            self.conn.execute("ALTER TABLE users ADD COLUMN source TEXT NOT NULL DEFAULT 'db'")

    # ------------------------------------------------------------ chung
    def q(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.lock:
            return [_row(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        with self.lock:
            return _row(self.conn.execute(sql, args).fetchone())

    def x(self, sql: str, args: tuple = ()) -> int:
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.lastrowid

    def insert(self, table: str, **cols) -> int:
        keys = list(cols)
        sql = f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})"
        return self.x(sql, tuple(_dump(cols[k]) for k in keys))

    def update(self, table: str, id_: int, **cols):
        if not cols:
            return
        sets = ",".join(f"{k}=?" for k in cols)
        self.x(f"UPDATE {table} SET {sets} WHERE id=?", tuple(_dump(v) for v in cols.values()) + (id_,))

    def meta_get(self, k: str, default: str = "") -> str:
        r = self.one("SELECT v FROM meta WHERE k=?", (k,))
        return r["v"] if r else default

    def meta_set(self, k: str, v: str):
        self.x("INSERT INTO meta(k, v) VALUES(?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))

    # ------------------------------------------------------------ job
    def job(self, job_id: int) -> dict | None:
        return self.one("SELECT * FROM jobs WHERE id=?", (job_id,))

    def update_job(self, job_id: int, **cols):
        self.update("jobs", job_id, updated_at=time.time(), **cols)

    def set_var(self, job_id: int, **vals):
        with self.lock:
            job = self.job(job_id)
            v = job["vars"] if job else {}
            v.update(vals)
            self.update_job(job_id, vars=v)

    def log(self, job_id: int, msg: str, node_id: str = ""):
        self.insert("logs", job_id=job_id, node_id=node_id, ts=time.time(), msg=msg)

    def event(self, job_id: int, kind: str, actor: str, text: str) -> int:
        return self.insert("events", job_id=job_id, kind=kind, actor=actor, text=text, created_at=time.time())

    # ------------------------------------------------------------ mẫu xuất theo bộ phim
    def preset(self, series: str) -> dict | None:
        if not (series or "").strip():
            return None
        r = self.one("SELECT * FROM series_presets WHERE series=?", (series.strip(),))
        return r["overrides"] if r else None

    def save_preset(self, series: str, overrides: dict, by: str = ""):
        if not (series or "").strip():
            return
        self.x("INSERT INTO series_presets(series, overrides, updated_at, updated_by) VALUES(?,?,?,?) "
               "ON CONFLICT(series) DO UPDATE SET overrides=excluded.overrides, updated_at=excluded.updated_at, "
               "updated_by=excluded.updated_by", (series.strip(), json.dumps(overrides, ensure_ascii=False), time.time(), by))

    def close(self):
        with self.lock:
            self.conn.close()
