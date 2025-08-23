# app/services/feeds.py
from __future__ import annotations
from typing import Dict, Any
from sqlalchemy import text
from ..db import engine
from ..config import settings

SCH = settings.ANALYTICS_SCHEMA

def _exec(sql: str, params: dict | None = None):
    with engine.begin() as conn:
        conn.execute(text(sql), params or {})

def _table_exists(table: str) -> bool:
    with engine.begin() as conn:
        r = conn.execute(text("""
            SELECT to_regclass(:tname) IS NOT NULL AS ok
        """), {"tname": table}).scalar()
        return bool(r)

def refresh_trend_mensal():
    # Requer: mrr(cliente_id, dt::date/datetime, mrr::numeric)
    _exec(f"CREATE SCHEMA IF NOT EXISTS {SCH};")
    _exec(f"DROP MATERIALIZED VIEW IF EXISTS {SCH}.trend_mensal;")
    _exec(f"""
    CREATE MATERIALIZED VIEW {SCH}.trend_mensal AS
    WITH m AS (
      SELECT DISTINCT ON (cliente_id, date_trunc('month', dt))
             cliente_id,
             date_trunc('month', dt)::date AS mes,
             mrr
      FROM mrr
      ORDER BY cliente_id, date_trunc('month', dt), dt DESC
    ),
    m2 AS (
      SELECT m.*,
             LAG(mrr) OVER (PARTITION BY cliente_id ORDER BY mes) AS mrr_prev
      FROM m m
    ),
    agg AS (
      SELECT mes,
             COUNT(*) FILTER (WHERE COALESCE(mrr_prev,0) > 0)                       AS logos_inicio,
             COUNT(*) FILTER (WHERE COALESCE(mrr_prev,0) > 0 AND mrr = 0)           AS logos_churn,
             SUM(GREATEST(0, mrr - COALESCE(mrr_prev,0)))                            AS expansion,
             SUM(LEAST(0,  mrr - COALESCE(mrr_prev,0)))                              AS contraction,
             SUM(mrr_prev)                                                           AS mrr_inicio,
             SUM(mrr)                                                                AS mrr_fim,
             COUNT(*)                                                                AS contas
      FROM m2
      GROUP BY mes
    )
    SELECT
      mes,
      EXTRACT(YEAR FROM mes)*12 + EXTRACT(MONTH FROM mes) AS mes_ord,
      CASE WHEN logos_inicio>0 THEN (logos_churn::float/logos_inicio)*100 ELSE 0 END AS churn_rate,
      ABS(contraction) AS rev_churn,
      CASE WHEN mrr_inicio>0 THEN ((mrr_fim - expansion) / mrr_inicio)*100 ELSE 100 END AS grr,
      CASE WHEN mrr_inicio>0 THEN (mrr_fim / mrr_inicio)*100 ELSE 100 END AS nrr
    FROM agg
    ORDER BY mes;
    """)
    _exec(f"CREATE INDEX IF NOT EXISTS idx_trend_mensal_mes ON {SCH}.trend_mensal(mes);")

def refresh_mrr_waterfall():
    # Requer: trend_mensal criado (usa o último mês para montar o waterfall)
    _exec(f"DROP MATERIALIZED VIEW IF EXISTS {SCH}.mrr_waterfall;")
    _exec(f"""
    CREATE MATERIALIZED VIEW {SCH}.mrr_waterfall AS
    WITH last AS (
      SELECT * FROM {SCH}.trend_mensal ORDER BY mes DESC LIMIT 1
    )
    SELECT 1 AS ordem, 'Início'::text    AS etapa, (SELECT mrr_fim - expansion + 0*rev_churn FROM last) AS valor UNION ALL
    SELECT 2, 'Novos',                   0                                                UNION ALL -- (se quiser, derive de mrr_prev=0 → mrr>0)
    SELECT 3, 'Expansão',                (SELECT (mrr_fim - ((grr/100.0)*(SELECT mrr_inicio FROM {SCH}.trend_mensal ORDER BY mes DESC LIMIT 1))) ) UNION ALL
    SELECT 4, 'Contração',               (SELECT -rev_churn FROM last)                    UNION ALL
    SELECT 5, 'Churn',                   (SELECT -rev_churn FROM last)                    UNION ALL  -- (aqui estamos simplificando: contração+churn juntos)
    SELECT 6, 'Final',                   (SELECT mrr_fim FROM last)
    ;
    """)
    _exec(f"CREATE INDEX IF NOT EXISTS idx_mrr_waterfall_ordem ON {SCH}.mrr_waterfall(ordem);")

def refresh_summary_risco():
    # Requer:
    #  - dados_clientes(cliente_id, segmento/cnae, uf, fat_faixa)
    #  - queue_priorizada OU risk_scores(cliente_id, risco 0-100)
    #  - mrr(cliente_id, mrr atual) para MRR por bucket
    #
    # Estratégia:
    #  - Se existir analytics.queue_priorizada, usamos ela (tem risco, mrr, cluster, renovacao).
    #  - Senão, se existir risk_scores, juntamos com dados_clientes + mrr para formar os buckets.
    _exec(f"DROP MATERIALIZED VIEW IF EXISTS {SCH}.summary_risco;")

    has_queue = _table_exists(f"{SCH}.queue_priorizada")
    if has_queue:
        _exec(f"""
        CREATE MATERIALIZED VIEW {SCH}.summary_risco AS
        WITH base AS (
          SELECT
            dc.cliente_id,
            COALESCE(dc.segmento, dc.ds_segmento, dc.ds_cnae, 'Sem Segmento') AS segmento,
            COALESCE(dc.uf, 'NA') AS uf,
            COALESCE(dc.fat_faixa, dc.fat_faixa_txt, 'Sem Faixa') AS faixa,
            qp.risco,
            qp.mrr
          FROM dados_clientes dc
          JOIN {SCH}.queue_priorizada qp USING (cliente_id)
        ),
        buck AS (
          SELECT *,
                 CASE WHEN risco >= 70 THEN 'Alto'
                      WHEN risco >= 40 THEN 'Médio'
                      ELSE 'Baixo' END AS bucket
          FROM base
        )
        SELECT 'Segmento'::text AS dim, segmento AS cat,
               COUNT(*) FILTER (WHERE bucket='Baixo') AS baixo,
               COUNT(*) FILTER (WHERE bucket='Médio') AS medio,
               COUNT(*) FILTER (WHERE bucket='Alto')  AS alto,
               SUM(mrr) FILTER (WHERE bucket='Baixo') AS mrr_baixo,
               SUM(mrr) FILTER (WHERE bucket='Médio') AS mrr_medio,
               SUM(mrr) FILTER (WHERE bucket='Alto')  AS mrr_alto
        FROM buck GROUP BY 1,2
        UNION ALL
        SELECT 'UF', uf, 
               COUNT(*) FILTER (WHERE bucket='Baixo'),
               COUNT(*) FILTER (WHERE bucket='Médio'),
               COUNT(*) FILTER (WHERE bucket='Alto'),
               SUM(mrr) FILTER (WHERE bucket='Baixo'),
               SUM(mrr) FILTER (WHERE bucket='Médio'),
               SUM(mrr) FILTER (WHERE bucket='Alto')
        FROM buck GROUP BY 1,2
        UNION ALL
        SELECT 'Faixa Faturamento', faixa,
               COUNT(*) FILTER (WHERE bucket='Baixo'),
               COUNT(*) FILTER (WHERE bucket='Médio'),
               COUNT(*) FILTER (WHERE bucket='Alto'),
               SUM(mrr) FILTER (WHERE bucket='Baixo'),
               SUM(mrr) FILTER (WHERE bucket='Médio'),
               SUM(mrr) FILTER (WHERE bucket='Alto')
        FROM buck GROUP BY 1,2
        ;
        """)
    else:
        # fallback via risk_scores + mrr
        _exec(f"""
        CREATE MATERIALIZED VIEW {SCH}.summary_risco AS
        WITH rs AS (
          SELECT cliente_id, risco FROM risk_scores  -- ajuste se o nome for outro
        ),
        mm AS (
          SELECT DISTINCT ON (cliente_id)
                 cliente_id,
                 mrr
          FROM mrr
          ORDER BY cliente_id, dt DESC NULLS LAST
        ),
        base AS (
          SELECT
            dc.cliente_id,
            COALESCE(dc.segmento, dc.ds_segmento, dc.ds_cnae, 'Sem Segmento') AS segmento,
            COALESCE(dc.uf, 'NA') AS uf,
            COALESCE(dc.fat_faixa, dc.fat_faixa_txt, 'Sem Faixa') AS faixa,
            rs.risco,
            mm.mrr
          FROM dados_clientes dc
          JOIN rs USING (cliente_id)
          LEFT JOIN mm USING (cliente_id)
        ),
        buck AS (
          SELECT *,
                 CASE WHEN risco >= 70 THEN 'Alto'
                      WHEN risco >= 40 THEN 'Médio'
                      ELSE 'Baixo' END AS bucket
          FROM base
        )
        SELECT 'Segmento'::text AS dim, segmento AS cat,
               COUNT(*) FILTER (WHERE bucket='Baixo') AS baixo,
               COUNT(*) FILTER (WHERE bucket='Médio') AS medio,
               COUNT(*) FILTER (WHERE bucket='Alto')  AS alto,
               SUM(mrr) FILTER (WHERE bucket='Baixo') AS mrr_baixo,
               SUM(mrr) FILTER (WHERE bucket='Médio') AS mrr_medio,
               SUM(mrr) FILTER (WHERE bucket='Alto')  AS mrr_alto
        FROM buck GROUP BY 1,2
        UNION ALL
        SELECT 'UF', uf, 
               COUNT(*) FILTER (WHERE bucket='Baixo'),
               COUNT(*) FILTER (WHERE bucket='Médio'),
               COUNT(*) FILTER (WHERE bucket='Alto'),
               SUM(mrr) FILTER (WHERE bucket='Baixo'),
               SUM(mrr) FILTER (WHERE bucket='Médio'),
               SUM(mrr) FILTER (WHERE bucket='Alto')
        FROM buck GROUP BY 1,2
        UNION ALL
        SELECT 'Faixa Faturamento', faixa,
               COUNT(*) FILTER (WHERE bucket='Baixo'),
               COUNT(*) FILTER (WHERE bucket='Médio'),
               COUNT(*) FILTER (WHERE bucket='Alto'),
               SUM(mrr) FILTER (WHERE bucket='Baixo'),
               SUM(mrr) FILTER (WHERE bucket='Médio'),
               SUM(mrr) FILTER (WHERE bucket='Alto')
        FROM buck GROUP BY 1,2
        ;
        """)
    _exec(f"CREATE INDEX IF NOT EXISTS idx_summary_risco_dim_cat ON {SCH}.summary_risco(dim,cat);")

def refresh_renovacao_janela():
    # Preferência: usar analytics.queue_priorizada (se existir) pois já traz janela de renovação.
    _exec(f"DROP MATERIALIZED VIEW IF EXISTS {SCH}.renovacao_janela;")
    if _table_exists(f"{SCH}.queue_priorizada"):
        _exec(f"""
        CREATE MATERIALIZED VIEW {SCH}.renovacao_janela AS
        WITH buck AS (
          SELECT
            CASE WHEN renovacao <= 30 THEN '0–30'
                 WHEN renovacao <= 60 THEN '31–60'
                 ELSE '61–90' END AS janela,
            mrr
          FROM {SCH}.queue_priorizada
        )
        SELECT
          CASE janela WHEN '0–30' THEN 1 WHEN '31–60' THEN 2 ELSE 3 END AS ordem,
          janela, SUM(mrr) AS mrr, COUNT(*) AS clientes
        FROM buck GROUP BY 1,2 ORDER BY 1;
        """)
    else:
        # fallback: sem fila, não há janela → cria vazio
        _exec(f"CREATE MATERIALIZED VIEW {SCH}.renovacao_janela AS SELECT 1 as ordem, '0–30'::text as janela, 0::numeric as mrr, 0::int as clientes WHERE FALSE;")

def refresh_clusters():
    # Se já existir analytics.queue_priorizada, derive clusters básicos
    _exec(f"DROP MATERIALIZED VIEW IF EXISTS {SCH}.clusters;")
    if _table_exists(f"{SCH}.queue_priorizada"):
        _exec(f"""
        CREATE MATERIALIZED VIEW {SCH}.clusters AS
        SELECT id, cliente_id, cliente, risco, mrr, cluster, renovacao
        FROM {SCH}.queue_priorizada;
        """)
    else:
        # fallback: usa risk_scores + mrr com cluster = 'Risco'
        _exec(f"""
        CREATE MATERIALIZED VIEW {SCH}.clusters AS
        WITH rs AS (SELECT cliente_id, risco FROM risk_scores),
        mm AS (
          SELECT DISTINCT ON (cliente_id) cliente_id, mrr
          FROM mrr ORDER BY cliente_id, dt DESC NULLS LAST
        ),
        dc AS (SELECT cliente_id, COALESCE(nome, razao_social, 'Cliente') AS cliente FROM dados_clientes)
        SELECT row_number() over()::int AS id,
               rs.cliente_id, dc.cliente, rs.risco, mm.mrr,
               CASE WHEN rs.risco>=70 THEN 'Alto Risco' WHEN rs.risco>=40 THEN 'Médio Risco' ELSE 'Baixo Risco' END AS cluster,
               NULL::int AS renovacao
        FROM rs LEFT JOIN mm USING(cliente_id) LEFT JOIN dc USING(cliente_id);
        """)

def refresh_nps_por_risco():
    _exec(f"DROP MATERIALIZED VIEW IF EXISTS {SCH}.nps_por_risco;")
    # Junta NPS relacional com buckets de risco a partir de clusters (já tem risco)
    if _table_exists(f"{SCH}.clusters") and _table_exists("nps_relacional"):
        _exec(f"""
        CREATE MATERIALIZED VIEW {SCH}.nps_por_risco AS
        WITH buck AS (
          SELECT cliente_id,
                 CASE WHEN risco>=70 THEN 'Alto'
                      WHEN risco>=40 THEN 'Médio'
                      ELSE 'Baixo' END AS risco_b
          FROM {SCH}.clusters
        ),
        nps AS (
          SELECT cliente_id, AVG(nota)::float AS nps
          FROM nps_relacional
          GROUP BY cliente_id
        )
        SELECT risco_b AS risco, AVG(nps) AS nps
        FROM buck JOIN nps USING (cliente_id)
        GROUP BY risco_b
        ORDER BY CASE risco_b WHEN 'Baixo' THEN 1 WHEN 'Médio' THEN 2 ELSE 3 END;
        """)
    else:
        _exec(f"CREATE MATERIALIZED VIEW {SCH}.nps_por_risco AS SELECT 'Baixo'::text AS risco, 0.0::float AS nps WHERE FALSE;")

def refresh_queue_priorizada():
    # Se já existir uma tabela mantida por outro processo, não sobrescreva.
    if _table_exists(f"{SCH}.queue_priorizada"):
        return
    # Constrói uma fila simples a partir de clusters (como fallback).
    _exec(f"""
    CREATE MATERIALIZED VIEW {SCH}.queue_priorizada AS
    SELECT id,
           cliente_id,
           COALESCE(cliente, CONCAT('Cliente ', id::text)) AS cliente,
           mrr,
           risco,
           cluster,
           COALESCE(renovacao, 90) AS renovacao,
           NULL::text AS uso30,
           NULL::int  AS tickets30,
           NULL::int  AS sla,
           NULL::int  AS nps,
           ARRAY[]::text[] AS motivos,
           NULL::text AS playbook,
           NULL::text AS dono,
           NULL::text AS segmento,
           NULL::text AS uf,
           NULL::text AS faixa
    FROM {SCH}.clusters
    ORDER BY (risco * COALESCE(mrr,0)) DESC;
    """)

def refresh_all() -> Dict[str, Any]:
    refresh_trend_mensal()
    refresh_mrr_waterfall()
    refresh_summary_risco()
    refresh_clusters()
    refresh_queue_priorizada()
    refresh_renovacao_janela()
    refresh_nps_por_risco()
    return {"schema": SCH, "feeds": [
        "trend_mensal", "mrr_waterfall", "summary_risco",
        "clusters", "queue_priorizada", "renovacao_janela", "nps_por_risco"
    ]}
