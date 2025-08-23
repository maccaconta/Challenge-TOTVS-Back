# app/api/feeds.py
from __future__ import annotations
from flask import Blueprint, request, jsonify
import time
from ..services.job_manager import JOB
from ..services import feeds as F

bp = Blueprint("feeds", __name__)

def _now_ms(): return int(time.time() * 1000)

@bp.post("/feeds/refresh")
def feeds_refresh():
    """
    body: { "async": true }  (default: true)
    """
    p = request.get_json(silent=True) or {}
    asynch = bool(p.get("async", True))

    if asynch:
        job_id = JOB.submit("refresh_feeds", F.refresh_all)
        return jsonify({"job_id": job_id, "status": "queued"}), 202

    t0 = _now_ms()
    try:
        out = F.refresh_all()
        return jsonify({"status": "ok", "duration_ms": _now_ms()-t0, **out})
    except Exception as e:
        return jsonify({"status": "error", "duration_ms": _now_ms()-t0, "error": str(e)}), 500

@bp.get("/feeds/job/<job_id>")
def feeds_job(job_id: str):
    row = JOB.get(job_id)
    if not row: return jsonify({"error":"job não encontrado"}), 404
    return jsonify(row)
