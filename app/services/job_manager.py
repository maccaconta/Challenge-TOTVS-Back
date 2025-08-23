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

class JobManager:
    def __init__(self, max_workers: int = 2):
        self.exec = ThreadPoolExecutor(max_workers=max_workers)
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self.lock = threading.Lock()
        self._inited = False  # <- novo: inicialização preguiçosa

    def _ensure_log_table(self):
        with engine.begin() as conn:
            conn.execute(text(f"""
                CREATE SCHEMA IF NOT EXISTS {getattr(settings,'ANALYTICS_SCHEMA','analytics')};
                CREATE TABLE IF NOT EXISTS {getattr(settings,'ANALYTICS_SCHEMA','analytics')}.ingest_log(
                  job_id        text primary key,
                  kind          text,
                  args          jsonb,
                  status        text,
                  started_at    timestamptz,
                  finished_at   timestamptz,
                  duration_ms   integer,
                  result        jsonb,
                  error         text
                )
            """))

    def _ensure(self):
        if self._inited:
            return
        try:
            self._ensure_log_table()
            self._inited = True
        except Exception as e:
            warnings.warn(f"[JobManager] adiando criação de tabela de log: {e}")

    def submit(self, kind: str, target: Callable[..., Dict[str, Any]], **kwargs) -> str:
        self._ensure()  # <- garante criação do log na 1ª submissão
        job_id = uuid.uuid4().hex
        with self.lock:
            self.jobs[job_id] = {
                "job_id": job_id, "kind": kind, "status": "queued",
                "started_at": None, "finished_at": None, "duration_ms": None,
                "result": None, "error": None, "args": kwargs,
            }
        self.exec.submit(self._runner, job_id, kind, target, kwargs)
        return job_id

    def _runner(self, job_id: str, kind: str, target: Callable[..., Dict[str, Any]], kwargs: dict):
        t0 = time.perf_counter()
        started = _now_iso()
        with self.lock:
            self.jobs[job_id]["status"] = "running"
            self.jobs[job_id]["started_at"] = started
        ok = True; out=None; err=None
        try:
            out = target(**kwargs) or {}
        except Exception as e:
            ok = False; err = str(e)
        finished = _now_iso()
        dt_ms = int((time.perf_counter() - t0) * 1000)
        with self.lock:
            self.jobs[job_id].update({
                "status": "ok" if ok else "error",
                "finished_at": finished,
                "duration_ms": dt_ms,
                "result": out,
                "error": err,
            })
            row = self.jobs[job_id].copy()

        # tenta persistir log; se falhar, só avisa
        try:
            with engine.begin() as conn:
                conn.execute(text(f"""
                    INSERT INTO {getattr(settings,'ANALYTICS_SCHEMA','analytics')}.ingest_log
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
                    "status": "ok" if ok else "error", "started_at": started,
                    "finished_at": finished, "duration_ms": dt_ms,
                    "result": str(out) if out is not None else "{}", "error": err
                })
        except Exception as e:
            warnings.warn(f"[JobManager] falha ao gravar ingest_log: {e}")

JOB = JobManager(max_workers=getattr(settings, "INGEST_WORKERS", 2))