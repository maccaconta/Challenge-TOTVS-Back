import pandas as pd
from sqlalchemy import text
from ..db import engine

def training_frame() -> pd.DataFrame:
    # exemplo: junta métricas de telemetria agregadas + NPS + MRR
    q = """
    WITH tel AS (
      SELECT cliente_id, date_trunc('month', dt)::date AS ym,
             avg(metric1) AS tel_avg
      FROM mv_dashboard
      GROUP BY 1,2
    ),
    nps AS (
      SELECT cliente_id, date_trunc('month', data)::date AS ym,
             avg(nota)::float AS nps_avg
      FROM nps_relacional
      GROUP BY 1,2
    ),
    rev AS (
      SELECT cliente_id, date_trunc('month', data)::date AS ym,
             avg(valor)::float AS mrr_avg
      FROM mrr
      GROUP BY 1,2
    )
    SELECT
      coalesce(tel.cliente_id, nps.cliente_id, rev.cliente_id) AS cliente_id,
      coalesce(tel.ym, nps.ym, rev.ym) AS ym,
      tel.tel_avg,
      nps.nps_avg,
      rev.mrr_avg,
      /* exemplo de target (ajuste ao seu dicionário):
         churn nos próximos 60 dias, placeholder 0/1 */
      0::int AS target
    FROM tel
    FULL OUTER JOIN nps ON nps.cliente_id=tel.cliente_id AND nps.ym=tel.ym
    FULL OUTER JOIN rev ON rev.cliente_id=coalesce(tel.cliente_id,nps.cliente_id)
                       AND rev.ym=coalesce(tel.ym,nps.ym)
    """
    return pd.read_sql(q, engine)
