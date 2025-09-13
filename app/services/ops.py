from flask import Blueprint, request, jsonify
import time, uuid, traceback
from concurrent.futures import ThreadPoolExecutor, Future
from sqlalchemy import text

from ..db import engine
from ..config import settings
from ..services import feeds, ml

bp = Blueprint("ops", __name__)

# ===== Job Manager (memória) =====
EXECUTOR = ThreadPoolExecutor(max_workers=max(settings.INGEST_WORKERS, 2))
JOBS: dict[str, Future] = {}

def _run_action(action: str, params: dict) -> dict:
    t0 = time.time()
    try:
        if action == "process_tables":
            res = feeds.refresh_all(engine)

        elif action == "calc_kpis":
            res = feeds.calc_kpis(engine)

        elif action == "refresh_feed":
            res = feeds.refresh_one(engine, params.get("name"))

        elif action == "telemetria_all":
            res = feeds.telemetria_all(
                engine,
                full=bool(params.get("full", False)),
                days=int(params.get("days", 30))
            )

        elif action == "telemetria_window":
            res = feeds.telemetria_window(engine, params.get("from"), params.get("to"))

        elif action == "train_churn":
            res = ml.train_churn(engine)

        elif action == "predict_churn":
            res = ml.predict_churn(engine)

        elif action == "train_cluster":
            res = ml.train_cluster(engine, n_clusters=int(params.get("n_clusters", 5)))

        elif action == "predict_cluster":
            res = ml.predict_cluster(engine)

        elif action == "truncate":
            # params: {"tables": ["t1","t2"], "schema": "analytics", "cascade": true}
            sch = (params.get("schema") or settings.ANALYTICS_SCHEMA).strip()
            tabs = params.get("tables") or []
            cascade = bool(params.get("cascade", True))
            if not tabs:
                raise ValueError("Parâmetro 'tables' é obrigatório")
            with engine.begin() as conn:
                for t in tabs:
                    conn.execute(text(
                        f'TRUNCATE TABLE "{sch}"."{t}" {"CASCADE" if cascade else ""}'
                    ))
            res = {"status":"ok", "truncated":[f'{sch}.{t}' for t in tabs]}

        else:
            res = {"status":"noop", "note":"ação desconhecida"}
        res["duration_s_total"] = round(time.time()-t0, 3)
        res["action"] = action
        res["params"] = params
        return res
    except Exception as e:
        return {
            "status":"error",
            "action": action,
            "params": params,
            "error": str(e),
            "trace": traceback.format_exc(limit=3),
            "duration_s_total": round(time.time()-t0, 3)
        }

ALLOWED = [
    "process_tables",      # SP analytics.refresh_all(trusted_schema)
    "calc_kpis",           # SP analytics.calc_kpis(trusted_schema)
    "refresh_feed",        # SP analytics.refresh_<feed>(trusted_schema)
    "telemetria_all",      # SP trusted.refresh_telemetria_all(full, days)
    "telemetria_window",   # SP trusted.refresh_telemetria_all(false, from, to)
    "train_churn", "predict_churn",
    "train_cluster", "predict_cluster",
    "truncate",            # TRUNCATE tabelas no schema (padrão analytics)
]

@bp.route("/ops/execute", methods=["POST"])
def execute():
    data = request.get_json(silent=True) or {}
    action = (data.get("action") or "").strip().lower()
    params = data.get("params") or {}
    do_async = bool(data.get("async", False))

    if action not in ALLOWED:
        return jsonify({
            "status":"error",
            "code":"INVALID_ACTION",
            "message":f"Ação inválida: '{action}'",
            "allowed": ALLOWED,
            "examples":[
                {"action":"process_tables"},
                {"action":"calc_kpis"},
                {"action":"refresh_feed","params":{"name":"summary_risco"}},
                {"action":"telemetria_all","params":{"full":False,"days":30}},
                {"action":"telemetria_window","params":{"from":"2025-01-01","to":"2025-02-01"}},
                {"action":"train_cluster","params":{"n_clusters":6}},
                {"action":"predict_churn"},
                {"action":"truncate","params":{"schema":"analytics","tables":["summary_risco","queue_priorizada"]}}
            ],
            "received":{"action":action,"params":params,"async":do_async}
        }), 400

    if do_async:
        job_id = uuid.uuid4().hex
        fut = EXECUTOR.submit(_run_action, action, params)
        JOBS[job_id] = fut
        return jsonify({"status":"accepted","job_id":job_id,"action":action,"params":params}), 202

    # síncrono
    res = _run_action(action, params)
    code = 200 if res.get("status") == "ok" or res.get("status") == "noop" else 500
    return jsonify(res), code

@bp.route("/ops/status/<job_id>", methods=["GET"])
def status(job_id: str):
    fut = JOBS.get(job_id)
    if not fut:
        return jsonify({"status":"error","code":"JOB_NOT_FOUND","job_id":job_id}), 404
    if not fut.done():
        return jsonify({"status":"running","job_id":job_id})
    return jsonify(fut.result())
