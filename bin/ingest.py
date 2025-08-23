# app/api/ingest.py
from __future__ import annotations
from flask import Blueprint, request, jsonify
import time
from ..services.job_manager import JOB
from ..services.ingest_tasks import task_ingest_by_name, task_run_all

bp = Blueprint("ingest", __name__)

def _now_ms(): return int(time.time() * 1000)

@bp.post("/ingest/by-name")
def ingest_by_name():
    """
    body:
      {
        "filename": "dados_clientes.csv",   # obrigatório (relativo a CSV_DIR)
        "table": "stg_override",            # opcional
        "separator": ";",                   # opcional
        "replace": true,                    # opcional (default: true)
        "async": true                       # opcional (default: true)
      }
    """
    p = request.get_json(silent=True) or {}
    filename  = str(p.get("filename","")).strip()
    table     = str(p.get("table","")).strip() or None
    separator = str(p.get("separator","")).strip() or None
    replace   = bool(p.get("replace", True))
    asynch    = bool(p.get("async", True))

    if not filename:
        return jsonify({"error":"filename é obrigatório"}), 400

    if asynch:
        job_id = JOB.submit("by_name", task_ingest_by_name, filename=filename, table=table, separator=separator, replace=replace)
        return jsonify({"job_id": job_id, "status": "queued"}), 202

    # síncrono (retorna somente ao final)
    t0 = _now_ms()
    try:
        out = task_ingest_by_name(filename=filename, table=table, separator=separator, replace=replace)
        dt = _now_ms() - t0
        return jsonify({"status":"ok", "duration_ms": dt, **out})
    except Exception as e:
        dt = _now_ms() - t0
        return jsonify({"status":"error", "duration_ms": dt, "error": str(e)}), 500

@bp.post("/ingest/run-all")
def ingest_run_all():
    """
    body:
      {
        "replace": true,   # default true (TRUNCATE cada stg_* antes)
        "async": true      # default true
      }
    """
    p = request.get_json(silent=True) or {}
    replace = bool(p.get("replace", True))
    asynch  = bool(p.get("async", True))

    if asynch:
        job_id = JOB.submit("run_all", task_run_all, replace=replace)
        return jsonify({"job_id": job_id, "status": "queued"}), 202

    t0 = _now_ms()
    try:
        out = task_run_all(replace=replace)
        dt = _now_ms() - t0
        return jsonify({"status":"ok", "duration_ms": dt, **out})
    except Exception as e:
        dt = _now_ms() - t0
        return jsonify({"status":"error", "duration_ms": dt, "error": str(e)}), 500

@bp.get("/ingest/job/<job_id>")
def ingest_job_status(job_id: str):
    row = JOB.get(job_id)
    if not row:
        return jsonify({"error":"job não encontrado"}), 404
    return jsonify(row)

@bp.get("/ingest/jobs")
def ingest_jobs_list():
    limit = int(request.args.get("limit","50"))
    return jsonify(JOB.list(limit=limit))
