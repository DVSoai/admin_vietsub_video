"""Kiểm tra sơ đồ quy trình và chạy một job theo sơ đồ (đi theo dây nối giữa các node).

Sơ đồ (workflows.graph):
  {"nodes": [{"id": "dl", "type": "engine.download", "name": "Tải video", "x": 200, "y": 170, "params": {...}}],
   "edges": [{"from": "dl", "port": "main", "to": "tr"}]}

Cách chạy: bắt đầu ở trigger hợp với nguồn job → chạy node → theo các dây ra từ cổng (port) node trả về.
Cổng duyệt trả wait → job sang 'waiting', lưu cursor; người duyệt bấm → job chạy tiếp từ cursor.
Node lỗi → job 'failed' (cursor giữ node lỗi để "Chạy lại" tiếp từ đó) + chạy nhánh trigger.error nếu có."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from .db import Database
from .engine import EngineError
from .nodes import REGISTRY, Result

MAX_VISITS = 10          # một node chạy quá số lần này trong một lượt thì coi là vòng lặp vô tận


class GraphError(ValueError):
    pass


def validate(graph: dict) -> list[str]:
    errs = []
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    ids = [n.get("id") for n in nodes]
    if len(set(ids)) != len(ids) or any(not i for i in ids):
        errs.append("Mỗi node cần id riêng, không trùng")
    by = {n.get("id"): n for n in nodes}
    for n in nodes:
        if n.get("type") not in REGISTRY:
            errs.append(f"Node {n.get('id')}: không biết loại {n.get('type')}")
    for e in edges:
        a, b = by.get(e.get("from")), by.get(e.get("to"))
        if not a or not b:
            errs.append(f"Dây {e.get('from')} → {e.get('to')}: node không tồn tại")
            continue
        ta, tb = REGISTRY.get(a.get("type")), REGISTRY.get(b.get("type"))
        if ta and e.get("port", "main") not in ta.out_ports({**ta.defaults(), **(a.get("params") or {})}):
            errs.append(f"Dây từ {a.get('name') or a['id']}: không có cổng ra “{e.get('port')}”")
        if tb and not tb.inputs:
            errs.append(f"Không nối dây vào trigger {b.get('name') or b['id']}")
    if not any(REGISTRY.get(n.get("type")) and REGISTRY[n["type"]].group == "trigger" and n["type"] != "trigger.error"
               for n in nodes):
        errs.append("Quy trình cần ít nhất một trigger (Job mới / Telegram Trigger)")
    return errs


@dataclass
class Ctx:
    """Thứ một node nhìn thấy khi chạy."""
    ex: "Executor"
    job: dict
    node: dict
    params: dict
    decision: dict | None = None
    error: dict = field(default_factory=dict)
    stop: threading.Event | None = None

    @property
    def vars(self) -> dict:
        return self.job["vars"]

    @property
    def settings(self):
        return self.ex.settings

    @property
    def data(self) -> dict:
        return {"job": self.job, "vars": self.vars, "node": self.node, "error": self.error,
                "message": self.error.get("message", "")}

    def log(self, msg: str):
        self.ex.db.log(self.job["id"], msg, self.node.get("id", ""))

    def emit(self, event: str, extra: dict):
        self.ex.notifier.emit(event, self.job, extra)

    def notify_telegram(self, text: str):
        return self.ex.notifier.telegram(text)

    def post_webhook(self, url: str, payload: dict):
        return self.ex.notifier.webhook(url, payload)

    def engine_run(self, cmd: str, args: list[str]) -> dict:
        jid, nid = self.job["id"], self.node.get("id", "")
        db = self.ex.db

        def on_record(r):
            t = r.get("type")
            if t == "start":
                db.log(jid, f"▶ engine {cmd} (pid {r.get('pid', '?')})", nid)
            elif t == "result":
                db.log(jid, f"✔ engine {cmd} xong sau {r.get('seconds', '?')}s", nid)
            elif t == "log":
                db.log(jid, r.get("msg", ""), nid)
            elif t == "progress":
                db.update_job(jid, progress=float(r.get("pct") or 0))
            elif t == "error":
                db.log(jid, "✖ " + str(r.get("msg", "")), nid)

        db.update_job(jid, progress=0)
        return self.ex.engine.run(cmd, args, on_record=on_record, stop=self.stop)


class Executor:
    def __init__(self, db: Database, engine, notifier, settings):
        self.db, self.engine, self.notifier, self.settings = db, engine, notifier, settings
        self._stops: dict[int, threading.Event] = {}
        self._lock = threading.Lock()

    def stop_event(self, job_id: int) -> threading.Event:
        with self._lock:
            return self._stops.setdefault(job_id, threading.Event())

    def request_stop(self, job_id: int):
        self.stop_event(job_id).set()

    # ------------------------------------------------------------ chạy
    def run(self, job_id: int):
        job = self.db.job(job_id)
        if not job:
            return
        wf = self.db.one("SELECT * FROM workflows WHERE id=?", (job["workflow_id"],))
        if not wf:
            return self._fail(job, {"id": "", "name": "quy trình"}, "Job không có quy trình (đã bị xoá?)", [])
        graph = wf["graph"]
        problems = validate(graph)
        if problems:
            return self._fail(job, {"id": "", "name": "quy trình"}, "Sơ đồ quy trình lỗi: " + "; ".join(problems), [])
        nodes = {n["id"]: n for n in graph["nodes"]}
        stop = self.stop_event(job_id)
        pending = list(job["cursor"] or [])
        if not pending:
            start = self._start_node(graph, job["source"])
            pending = [{"node": start["id"]}]
            self.db.event(job_id, "system", "hệ thống", f"Bắt đầu quy trình “{wf['name']}”")
        visits: dict[str, int] = {}
        while pending:
            entry = pending.pop(0)
            node = nodes.get(entry["node"])
            if not node:
                continue
            visits[node["id"]] = visits.get(node["id"], 0) + 1
            if visits[node["id"]] > MAX_VISITS:
                return self._fail(self.db.job(job_id), node, f"Node chạy quá {MAX_VISITS} lần — kiểm tra dây vòng lặp", pending)
            if stop.is_set():
                return self._stopped(self.db.job(job_id), node, [entry] + pending, None)
            self.db.update_job(job_id, cursor=[entry] + pending)
            job = self.db.job(job_id)
            outcome = self._run_node(job, node, entry.get("decision"))
            kind = outcome[0]
            if kind == "wait":
                self.db.update_job(job_id, state="waiting", cursor=[{"node": node["id"]}] + pending, progress=0)
                return
            if kind == "stopped":
                return self._stopped(self.db.job(job_id), node, [entry] + pending, outcome[1])
            if kind == "failed" and stop.is_set():
                return self._stopped(self.db.job(job_id), node, [entry] + pending, outcome[1])
            if kind == "failed":
                return self._fail(self.db.job(job_id), node, outcome[2], pending, run_id=outcome[1])
            res: Result = outcome[1]
            nxt = [{"node": e["to"]} for e in graph.get("edges", [])
                   if e.get("from") == node["id"] and e.get("port", "main") == res.port]
            pending = nxt + pending                   # đi sâu theo nhánh vừa chọn trước
            self.db.update_job(job_id, cursor=pending)
        job = self.db.job(job_id)
        self.db.update_job(job_id, state="done", cursor=[], progress=100, current_node="")
        self.db.event(job_id, "system", "hệ thống", "Quy trình chạy xong")
        self.notifier.emit("job.done", self.db.job(job_id))

    def _start_node(self, graph: dict, source: str) -> dict:
        trig = [n for n in graph["nodes"] if REGISTRY[n["type"]].group == "trigger" and n["type"] != "trigger.error"]
        want = "trigger.telegram" if source == "telegram" else "trigger.manual"
        return next((n for n in trig if n["type"] == want), trig[0])

    def _run_node(self, job: dict, node: dict, decision):
        t = REGISTRY[node["type"]]
        params = {**t.defaults(), **(node.get("params") or {})}
        name = node.get("name") or t.label
        self.db.update_job(job["id"], current_node=node["id"])
        retries = int(params.get("_retries", t.retries) or 0)
        stop = self.stop_event(job["id"])
        attempt = 0
        while True:
            attempt += 1
            run_id = self.db.insert("node_runs", job_id=job["id"], node_id=node["id"], node_type=t.type, node_name=name,
                                    status="running", attempt=attempt, started_at=time.time())
            ctx = Ctx(self, job, node, params, decision, stop=stop)
            try:
                res = t.run(ctx) or Result()
            except EngineError as e:
                if e.stopped:
                    self.db.update("node_runs", run_id, status="stopped", error=str(e), finished_at=time.time())
                    return ("stopped", run_id)
                self.db.update("node_runs", run_id, status="failed", error=str(e), finished_at=time.time())
                if e.retryable and attempt <= retries and not stop.is_set():
                    self.db.log(job["id"], f"↻ {name} lỗi, thử lại lần {attempt}/{retries}: {e}", node["id"])
                    if not stop.wait(min(30, 3 * attempt)):
                        continue
                return ("failed", run_id, str(e))
            except Exception as e:  # noqa: BLE001
                self.db.update("node_runs", run_id, status="failed", error=f"{type(e).__name__}: {e}"
                               if not isinstance(e, ValueError) else str(e), finished_at=time.time())
                return ("failed", run_id, str(e) or type(e).__name__)
            if res.vars:
                self.db.set_var(job["id"], **res.vars)
            if res.wait:
                self.db.update("node_runs", run_id, status="waiting", output=res.output)
                self.db.event(job["id"], "system", "hệ thống", f"Dừng ở {name}, chờ duyệt")
                return ("wait", run_id)
            skipped = res.output.get("skipped")
            self.db.update("node_runs", run_id, status="skipped" if skipped else "done",
                           port=res.port, output=res.output, finished_at=time.time())
            if t.group == "engine" and not skipped:
                self.notifier.emit("step.finished", self.db.job(job["id"]), {"node": node})
            return ("done", res)

    def _stopped(self, job, node, cursor, run_id):
        self.db.update_job(job["id"], state="stopped", cursor=cursor)
        self.db.event(job["id"], "system", "hệ thống", f"Đã tạm dừng ở {node.get('name') or node.get('id')}")
        self.notifier.emit("job.stopped", self.db.job(job["id"]), {"node": node})

    def _fail(self, job, node, message: str, pending: list, run_id=None):
        cursor = ([{"node": node["id"]}] if node.get("id") else []) + list(pending)
        self.db.update_job(job["id"], state="failed", error=message, cursor=cursor)
        self.db.event(job["id"], "system", "hệ thống", f"Lỗi ở {node.get('name') or node.get('id')}: {message}")
        fresh = self.db.job(job["id"])
        extra = {"node": node, "error": message}
        self.notifier.emit("step.failed", fresh, extra)
        self.notifier.emit("job.failed", fresh, extra)
        self._run_error_branch(fresh, node, message)

    def _run_error_branch(self, job, failed_node, message):
        """Chạy các nhánh bắt đầu từ trigger.error (vd gửi Telegram). Lỗi trong nhánh này chỉ ghi log."""
        wf = self.db.one("SELECT * FROM workflows WHERE id=?", (job["workflow_id"],))
        if not wf:
            return
        graph = wf["graph"]
        nodes = {n["id"]: n for n in graph.get("nodes", [])}
        pending = [n["id"] for n in graph.get("nodes", []) if n.get("type") == "trigger.error"]
        err = {"node": failed_node.get("name") or failed_node.get("id"), "message": message}
        seen = 0
        while pending and seen < 20:
            seen += 1
            node = nodes.get(pending.pop(0))
            if not node:
                continue
            t = REGISTRY[node["type"]]
            params = {**t.defaults(), **(node.get("params") or {})}
            run_id = self.db.insert("node_runs", job_id=job["id"], node_id=node["id"], node_type=t.type,
                                    node_name=node.get("name") or t.label, status="running", started_at=time.time())
            try:
                res = t.run(Ctx(self, self.db.job(job["id"]), node, params, None, err)) or Result()
            except Exception as e:  # noqa: BLE001
                self.db.update("node_runs", run_id, status="failed", error=str(e), finished_at=time.time())
                self.db.log(job["id"], f"Nhánh báo lỗi: {node.get('name')} lỗi — {e}", node["id"])
                continue
            self.db.update("node_runs", run_id, status="done", port=res.port, output=res.output, finished_at=time.time())
            pending += [e["to"] for e in graph.get("edges", []) if e.get("from") == node["id"] and e.get("port", "main") == res.port]
