# app/services/job_manager.py
from __future__ import annotations
import threading, time, uuid, warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional, List
from ..config import settings
from ..db import engine
from sqlalchemy import text

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

class Cancelled(Exception):
    pass

class JobManager:
    def __init__(self, max_workers: int = 2):
        self.exec = ThreadPoolExecutor(max_workers=max_workers)
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self.lock = threading.Lock()
        self._inited = False
        self._cancel: set[str] = set()   # <- ids cancelados

    def _ensure_log_table(self):
        sch = getattr(settings, "ANALYTICS_SCHEMA", "analytics")
        with engine.begin() as conn:
            conn.execute(text(f"""
                CREATE SCHEMA IF NOT EXISTS {sch};
                CREATE TABLE IF NOT EXISTS {sch}.ingest_log(
                  job_id        text primary key,
                  kind          text,
                  args          jsonb,
                  status        text,          -- queued|running|ok|error|cancelled
                  started_at    timestamptz,
                  finished_at   timestamptz,
                  duration_ms   integer,
                  result        jsonb,
                  error         text
                )
            """))

    def _ensure(self):
        if self._inited: return
        try:
            self._ensure_log_table()
            self._inited = True
        except Exception as e:
            warnings.warn(f"[JobManager] adiando criação de tabela de log: {e}")

    def submit(self, kind: str, target: Callable[..., Dict[str, Any]], **kwargs) -> str:
        self._ensure()
        job_id = uuid.uuid4().hex
        with self.lock:
            self.jobs[job_id] = {
                "job_id": job_id, "kind": kind, "status": "queued",
                "started_at": None, "finished_at": None, "duration_ms": None,
                "result": None, "error": None, "args": kwargs,
            }
        self.exec.submit(self._runner, job_id, kind, target, kwargs)
        return job_id

    def request_cancel(self, job_id: str) -> bool:
        with self.lock:
            if job_id in self.jobs and self.jobs[job_id]["status"] in {"queued","running"}:
                self._cancel.add(job_id)
                return True
            return False

    def is_cancelled(self, job_id: str) -> bool:
        return job_id in self._cancel

    def _runner(self, job_id: str, kind: str, target: Callable[..., Dict[str, Any]], kwargs: dict):
        t0 = time.perf_counter()
        started = _now_iso()
        with self.lock:
            self.jobs[job_id]["status"] = "running"
            self.jobs[job_id]["started_at"] = started

        status = "ok"; out=None; err=None
        try:
            # passa helpers para a task
            def cancelled(): return self.is_cancelled(job_id)
            out = target(job_id=job_id, is_cancelled=cancelled, **kwargs) or {}
            if self.is_cancelled(job_id):
                status = "cancelled"
        except Cancelled:
            status = "cancelled"
        except Exception as e:
            status = "error"; err = str(e)

        finished = _now_iso()
        dt_ms = int((time.perf_counter() - t0) * 1000)
        with self.lock:
            self.jobs[job_id].update({
                "status": status, "finished_at": finished,
                "duration_ms": dt_ms, "result": out, "error": err
            })
            row = self.jobs[job_id].copy()

        # tentativa de log em banco (best-effort)
        sch = getattr(settings, "ANALYTICS_SCHEMA", "analytics")
        try:
            with engine.begin() as conn:
                conn.execute(text(f"""
                    INSERT INTO {sch}.ingest_log
                    (job_id, kind, args, status, started_at, finished_at, duration_ms, result, error)
                    VALUES (:job_id, :kind, to_jsonb(:args::text)::jsonb, :status,
                            :started_at::timestamptz, :finished_at::timestamptz,
                            :duration_ms, to_jsonb(:result::text)::jsonb, :error)
                    ON CONFLICT (job_id) DO UPDATE
                    SET status = EXCLUDED.status,
                        finished_at = EXCLUDED.finished_at,
                        duration_ms = EXCLUDED.duration_ms,
                        result = EXCLUDED.result,
                        error = EXCLUDED.error
                """), {
                    "job_id": job_id, "kind": kind, "args": str(kwargs),
                    "status": status, "started_at": started, "finished_at": finished,
                    "duration_ms": dt_ms, "result": str(out) if out is not None else "{}", "error": err
                })
        except Exception as e:
            warnings.warn(f"[JobManager] falha ao gravar ingest_log: {e}")

JOB = JobManager(max_workers=getattr(settings, "INGEST_WORKERS", 2))
