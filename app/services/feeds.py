from sqlalchemy.engine import Engine
from .dbtools import call_sp
from ..config import settings

SCH  = settings.ANALYTICS_SCHEMA        # destino (dashboard)
FSCH = settings.FEATURES_SCHEMA         # fonte: use 'trusted' no .env

# === Analytics: tudo de uma vez (recria/resume todas as tabelas do dashboard)
# Esperado no DB: CREATE PROCEDURE analytics.refresh_all(trusted_schema text)
def refresh_all(engine: Engine) -> dict:
    return call_sp(engine, SCH, "refresh_all", {"trusted_schema": FSCH})

# === Analytics: apenas KPIs (separado, se você tiver essa SP)
# Esperado no DB: CREATE PROCEDURE analytics.calc_kpis(trusted_schema text)
def calc_kpis(engine: Engine) -> dict:
    return call_sp(engine, SCH, "calc_kpis", {"trusted_schema": FSCH})

# === Analytics: feed individual
# Esperadas no DB (exemplos):
#   analytics.refresh_trend_mensal(trusted_schema text)
#   analytics.refresh_mrr_waterfall(trusted_schema text)
#   analytics.refresh_summary_risco(trusted_schema text)
#   analytics.refresh_clusters(trusted_schema text)
#   analytics.refresh_queue_priorizada(trusted_schema text)
#   analytics.refresh_renovacao_janela(trusted_schema text)
#   analytics.refresh_nps_por_risco(trusted_schema text)
def refresh_one(engine: Engine, name: str) -> dict:
    name = (name or "").strip().lower()
    mapping = {
        "trend_mensal": "refresh_trend_mensal",
        "mrr_waterfall": "refresh_mrr_waterfall",
        "summary_risco": "refresh_summary_risco",
        "clusters": "refresh_clusters",
        "queue_priorizada": "refresh_queue_priorizada",
        "renovacao_janela": "refresh_renovacao_janela",
        "nps_por_risco": "refresh_nps_por_risco",
    }
    proc = mapping.get(name)
    if not proc:
        raise ValueError(f"feed desconhecido: {name}")
    return call_sp(engine, SCH, proc, {"trusted_schema": FSCH})

# === Telemetria (no schema trusted)
# Esperado no DB: trusted.refresh_telemetria_all(p_full boolean, p_from timestamp, p_to timestamp, p_days int)
def telemetria_all(engine: Engine, full: bool = False, days: int = 30) -> dict:
    return call_sp(engine, "trusted", "refresh_telemetria_all", {
        "p_full": full, "p_from": None, "p_to": None, "p_days": days
    })

def telemetria_window(engine: Engine, from_ts: str, to_ts: str) -> dict:
    return call_sp(engine, "trusted", "refresh_telemetria_all", {
        "p_full": False, "p_from": from_ts, "p_to": to_ts, "p_days": 30
    })
