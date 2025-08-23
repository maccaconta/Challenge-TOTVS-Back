# app/services/ops.py
from __future__ import annotations
import time
from typing import Callable, Dict, Any, List
from sqlalchemy import text
from ..db import engine
from . import feeds as F
from .reporting import dashboard_summary
from .ml import (
    train_churn_model, predict_churn_model,
    train_cluster_model, predict_cluster_model,
)


def _run_feeds(log, is_cancelled):
    """Tenta stepped; se não existir, cai para refresh_all() com log único."""
    if hasattr(F, "refresh_all_stepped"):
        return F.refresh_all_stepped(log, is_cancelled)
    log("[feeds] refresh_all_stepped ausente; usando refresh_all()")
    t0 = time.perf_counter()
    out = F.refresh_all()
    log(f"[feeds] refresh_all() ok ({time.perf_counter()-t0:.2f}s)")
    return out

class RunLog:
    def __init__(self, title: str):
        self.title = title
        self.t0 = time.perf_counter()
        self.lines: List[str] = []
    def log(self, msg: str):
        stamp = f"{(time.perf_counter()-self.t0):6.2f}s"
        line = f"[{self.title}] {stamp} {msg}"
        print(line, flush=True)
        self.lines.append(line)
    def finish(self) -> Dict[str, Any]:
        dt = time.perf_counter() - self.t0
        self.log(f"FIM (duracao {dt:.2f}s)")
        return {"duration_s": round(dt, 3), "logs": self.lines}

def process_tables(log, is_cancelled):
    log("INÍCIO: processar tabelas raw → analytics")
    _run_feeds(log, is_cancelled)
    summary = dashboard_summary()
    log(f"RESUMO: {summary}")
    return {"ok": True, "report": summary}

def calc_kpis(log, is_cancelled):
    log("INÍCIO: calcular KPIs (usa materialized views)")
    _run_feeds(log, is_cancelled)
    summary = dashboard_summary()
    log(f"RESUMO: {summary}")
    return {"ok": True, "report": summary}

def reprocess_tables(log, is_cancelled):
    log("INÍCIO: reprocessar (full refresh)")
    _run_feeds(log, is_cancelled)
    summary = dashboard_summary()
    log(f"RESUMO: {summary}")
    return {"ok": True, "report": summary}

def truncate_dashboard(log: Callable[[str], None], tables: List[str] | None = None) -> Dict[str, Any]:
    sch = "analytics"
    if not tables:
        tables = ["trend_mensal","mrr_waterfall","summary_risco","clusters","queue_priorizada","renovacao_janela","nps_por_risco","risk_scores","clusters_labels","clusters_labels_scoring"]
    ok = []
    with engine.begin() as conn:
        for t in tables:
            full = f"{sch}.{t}"
            log(f"TRUNCATE {full}")
            conn.execute(text(f"DROP MATERIALIZED VIEW IF EXISTS {full} CASCADE;"))
            conn.execute(text(f"DROP TABLE IF EXISTS {full} CASCADE;"))
            ok.append(full)
    return {"dropped": ok}

# ---------- Entradas de catálogo de ações ----------
ACTIONS: Dict[str, Callable[..., Dict[str, Any]]] = {
    "process_tables": process_tables,
    "calc_kpis":      calc_kpis,
    "reprocess":      reprocess_tables,
    "train_churn":    lambda log, is_cancelled, **p: train_churn_model(log),
    "predict_churn":  lambda log, is_cancelled, **p: predict_churn_model(log),
    "train_cluster":  lambda log, is_cancelled, n_clusters=4, **p: train_cluster_model(log, n_clusters=int(n_clusters)),
    "predict_cluster":lambda log, is_cancelled, **p: predict_cluster_model(log),
    "truncate":       lambda log, is_cancelled, tables=None, **p: truncate_dashboard(log, tables),
}
