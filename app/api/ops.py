from __future__ import annotations
"""
ops.py — Orquestra ações de processamento/ML via API.

Endpoints:
  POST /api/ops/execute            -> executa ação (sync/async) com logs e relatório
  GET  /api/ops/jobs               -> lista jobs
  GET  /api/ops/job/<job_id>       -> status + logs + resultado
  POST /api/ops/cancel/<job_id>    -> cancela job (best-effort)

Ações (Body JSON: {"action": "...", "params": {...}, "async": true|false}):
  - process_tables     : processa raw/features -> analytics (MVs/tabelas do dashboard)
  - calc_kpis          : idem (atalho)
  - reprocess          : idem (atalho)
  - train_churn        : treina modelo de churn (usa FEATURES_SCHEMA)
  - predict_churn      : prediz churn e grava risk_scores (FEATURES_SCHEMA)
  - train_cluster      : treina KMeans (params: n_clusters)
  - predict_cluster    : prediz clusters_labels_scoring
  - truncate           : TRUNCATE tabelas do schema analytics (params: tables=[...])

Overrides por chamada:
  - params.schema_analytics  -> override de settings.ANALYTICS_SCHEMA
  - params.schema_features   -> override de settings.FEATURES_SCHEMA
"""

import time
from typing import Any, Callable, Dict, List

from flask import Blueprint, jsonify, request
from sqlalchemy import text

from ..config import settings
from ..db import engine
from ..services import feeds as F
from ..services import ml as ML
from ..services.reporting import dashboard_summary
from ..services.job_manager import JOB  # seu JobManager

bp = Blueprint("ops", __name__)

# -------------------- helpers de execução/log --------------------

def _now() -> float:
    return time.perf_counter()

class _SyncLog:
    def __init__(self, tag: str):
        self.tag = tag
        self.t0 = _now()
        self.lines: List[str] = []

    def log(self, msg: str) -> None:
        dt = _now() - self.t0
        line = f"[{self.tag}] {dt:6.2f}s {msg}"
        print(line, flush=True)
        self.lines.append(line)

    def duration_s(self) -> float:
        return _now() - self.t0

# ---------------------------- ações -----------------------------

def _run_feeds(log: Callable[[str], None], cancelled: Callable[[], bool], sch: str, fsch: str) -> Dict[str, Any]:
    """Executa pipeline de geração das tabelas do dashboard (POSICIONAIS)."""
    log(f"[feeds] start (SCH={sch}, FSCH={fsch})")
    res = F.refresh_all_stepped(log, cancelled, sch, fsch)  # <<< POSICIONAIS
    log(f"[feeds] end status={res.get('status')}")
    return res

def _action_process_tables(log, cancelled, sch, fsch) -> Dict[str, Any]:
    log("INÍCIO: processar tabelas raw/features → analytics")
    _run_feeds(log, cancelled, sch, fsch)
    summary = dashboard_summary(SCH=sch)
    log(f"RESUMO: {summary}")
    return {"ok": True, "report": summary, "SCH": sch, "FSCH": fsch}

def _action_calc_kpis(log, cancelled, sch, fsch) -> Dict[str, Any]:
    return _action_process_tables(log, cancelled, sch, fsch)

def _action_reprocess(log, cancelled, sch, fsch) -> Dict[str, Any]:
    return _action_process_tables(log, cancelled, sch, fsch)

def _action_train_churn(log, cancelled, sch, fsch, params) -> Dict[str, Any]:
    return ML.train_churn_model(log, features_schema=fsch)

def _action_predict_churn(log, cancelled, sch, fsch, params) -> Dict[str, Any]:
    return ML.predict_churn_model(log, features_schema=fsch)

def _action_train_cluster(log, cancelled, sch, fsch, params) -> Dict[str, Any]:
    n = int(params.get("n_clusters", 4))
    return ML.train_cluster_model(log, n_clusters=n, features_schema=fsch)

def _action_predict_cluster(log, cancelled, sch, fsch, params) -> Dict[str, Any]:
    return ML.predict_cluster_model(log, features_schema=fsch)

def _action_truncate(log, cancelled, sch, fsch, params) -> Dict[str, Any]:
    """
    TRUNCATE tabelas específicas no schema analytics (ou override via params).
    Params:
      tables: ["nome1","nome2",...]
    """
    tables = params.get("tables") or []
    if not isinstance(tables, list) or not tables:
        raise RuntimeError("Parâmetro 'tables' obrigatório (lista de nomes).")

    ok, errors = [], []
    with engine.begin() as conn:
        for name in tables:
            try:
                log(f"TRUNCATE {sch}.{name} ...")
                conn.execute(text(f'DELETE FROM "{sch}"."{name}"'))  # DELETE (mais permissivo que TRUNCATE em MV)
                ok.append(f"{sch}.{name}")
            except Exception as e:
                errors.append({"table": f"{sch}.{name}", "error": str(e)})
    return {"truncated": ok, "errors": errors}

ACTIONS_SYNC = {
    "process_tables": _action_process_tables,
    "calc_kpis":      _action_calc_kpis,
    "reprocess":      _action_reprocess,
}

ACTIONS_ML = {
    "train_churn":     _action_train_churn,
    "predict_churn":   _action_predict_churn,
    "train_cluster":   _action_train_cluster,
    "predict_cluster": _action_predict_cluster,
    "truncate":        _action_truncate,
}

ACTIONS = {**ACTIONS_SYNC, **ACTIONS_ML}

# ------------------------- endpoints -------------------------

@bp.post("/ops/execute")
def ops_execute():
    """
    Executa uma ação (sync/async).
    Body JSON OU querystring:
      {
        "action": "process_tables",
        "params": { "schema_analytics": "analytics", "schema_features": "public", ... },
        "async": true
      }
    """
    pjson  = request.get_json(silent=True) or {}
    action = (pjson.get("action") or request.args.get("action") or request.form.get("action") or "").strip()
    params = pjson.get("params") or {}
    asynch = bool(str(pjson.get("async", request.args.get("async", "true"))).lower() in ("1","true","yes","on"))

    if action not in ACTIONS:
        return jsonify({
            "status":  "error",
            "code":    "INVALID_ACTION",
            "message": f"Ação inválida: '{action}'",
            "allowed": list(ACTIONS.keys()),
            "received": {"action": action, "params": params, "async": asynch},
            "examples": [
                {"action":"process_tables"},
                {"action":"train_cluster","params":{"n_clusters":5}},
                {"action":"truncate","params":{"tables":["summary_risco"]},"async":False}
            ]
        }), 400

    sch  = (params.get("schema_analytics") or settings.ANALYTICS_SCHEMA or "analytics").strip()
    fsch = (params.get("schema_features")  or settings.FEATURES_SCHEMA  or "public").strip()

    # SYNC
    if not asynch:
        tag = action
        slog = _SyncLog(tag)
        slog.log("JOB SYNC INÍCIO")
        try:
            if action in ACTIONS_SYNC:
                res = ACTIONS_SYNC[action](slog.log, lambda: False, sch, fsch)  # POSICIONAIS
            else:
                res = ACTIONS_ML[action](slog.log, lambda: False, sch, fsch, params)
            dur = round(slog.duration_s(), 3)
            slog.log(f"FIM (duracao {dur}s)")
            return jsonify({
                "status": "ok",
                "action": action,
                "duration_s": dur,
                "logs": slog.lines,
                "result": res,
                "SCH": sch, "FSCH": fsch
            })
        except Exception as e:
            dur = round(slog.duration_s(), 3)
            slog.log(f"ERRO: {e}")
            return jsonify({
                "status": "error",
                "action": action,
                "duration_s": dur,
                "logs": slog.lines,
                "error": str(e),
                "SCH": sch, "FSCH": fsch
            }), 500

    # ASYNC
    def _job_target(log, cancelled):
        if action in ACTIONS_SYNC:
            return ACTIONS_SYNC[action](log, cancelled, sch, fsch)
        else:
            return ACTIONS_ML[action](log, cancelled, sch, fsch, params)

    try:
        job_id = JOB.submit(name=action, target=_job_target)
        return jsonify({"job_id": job_id, "status": "queued", "action": action, "SCH": sch, "FSCH": fsch}), 202
    except Exception as e:
        return jsonify({
            "status": "error",
            "code": "ASYNC_UNAVAILABLE",
            "message": f"Falha ao enfileirar job: {e}. Tente com async=false."
        }), 503


@bp.get("/ops/jobs")
def ops_jobs():
    try:
        jobs = JOB.list()
        return jsonify({"status": "ok", "jobs": jobs})
    except Exception as e:
        return jsonify({"status": "error", "code": "JOBS_LIST_FAILED", "error": str(e)}), 500


@bp.get("/ops/job/<job_id>")
def ops_job(job_id: str):
    try:
        info = JOB.get(job_id)
        return jsonify(info)
    except Exception as e:
        return jsonify({"status": "error", "code": "JOB_GET_FAILED", "job_id": job_id, "error": str(e)}), 500


@bp.post("/ops/cancel/<job_id>")
def ops_cancel(job_id: str):
    try:
        ok = JOB.cancel(job_id)
        return jsonify({"status": "ok" if ok else "not_found", "job_id": job_id})
    except Exception as e:
        return jsonify({"status": "error", "code": "JOB_CANCEL_FAILED", "job_id": job_id, "error": str(e)}), 500
