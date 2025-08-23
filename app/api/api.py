# app/api/ops.py
from __future__ import annotations
from flask import Blueprint, request, jsonify
import time
from ..services.job_manager import JOB
from ..services.ops import ACTIONS, RunLog

bp = Blueprint("ops", __name__)

def _now_ms(): return int(time.time() * 1000)

@bp.post("/ops/execute")
def ops_execute():
    """
    body:
      {
        "action": "process_tables" | "calc_kpis" | "reprocess" |
                  "train_churn" | "predict_churn" |
                  "train_cluster" | "predict_cluster" |
                  "truncate",
        "params": {...},      # ex: {"n_clusters": 5}, {"tables": ["summary_risco"]}
        "async": true         # default: true
      }
    """
    p = request.get_json(silent=True) or {}
    action = (p.get("action") or "").strip()
    params = p.get("params") or {}
    asynch = bool(p.get("async", True))
    if action not in ACTIONS:
        return jsonify({"error": f"ação inválida: {action}", "allowed": list(ACTIONS.keys())}), 400

    def runner(job_id=None, is_cancelled=lambda: False, **kwargs):
        rl = RunLog(action)
        rl.log(f"JOB {job_id or '-'} INÍCIO")
        try:
            out = ACTIONS[action](rl.log, is_cancelled, **params)
            payload = {"status": "ok", "action": action, **out, **rl.finish()}
        except Exception as e:
            rl.log(f"ERRO: {e}")
            payload = {"status": "error", "action": action, "error": str(e), **rl.finish()}
        return payload

    if asynch:
        job_id = JOB.submit(action, runner)
        return jsonify({"job_id": job_id, "status": "queued", "action": action}), 202

    t0 = _now_ms()
    out = runner()
    return jsonify({"duration_ms": _now_ms()-t0, **out})

@bp.post("/ops/cancel/<job_id>")
def ops_cancel(job_id: str):
    ok = JOB.request_cancel(job_id)
    return (jsonify({"job_id": job_id, "cancel_requested": ok}), 202 if ok else 404)

@bp.get("/ops/job/<job_id>")
def ops_job(job_id: str):
    row = JOB.get(job_id)
    if not row: return jsonify({"error":"job não encontrado"}), 404
    return jsonify(row)

@bp.get("/ops/jobs")
def ops_jobs():
    return jsonify(JOB.list(limit=int(request.args.get("limit","50"))))
