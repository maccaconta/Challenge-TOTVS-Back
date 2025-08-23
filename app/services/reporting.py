# app/services/reporting.py
from __future__ import annotations
from typing import Dict, List
from sqlalchemy import text
from ..db import engine
from ..config import settings

SCH = getattr(settings, "ANALYTICS_SCHEMA", "analytics")

def count_obj(obj: str) -> int:
    # tenta tratar view materializada e tabela
    with engine.begin() as conn:
        try:
            return int(conn.execute(text(f"SELECT COUNT(*) FROM {SCH}.{obj}")).scalar() or 0)
        except Exception:
            return 0

def dashboard_summary(SCH: str | None = None) -> Dict[str, int]:
    from ..config import settings
    SCH = SCH or getattr(settings, "ANALYTICS_SCHEMA", "analytics")
    objs = ["trend_mensal","mrr_waterfall","summary_risco","clusters","queue_priorizada","renovacao_janela","nps_por_risco","risk_scores","clusters_labels","clusters_labels_scoring"]
    return { o: count_obj(f"{SCH}.{o}") for o in objs }
