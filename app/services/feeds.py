from __future__ import annotations
"""
feeds.py — Gera/atualiza tabelas do dashboard no schema de analytics
a partir de fontes no schema de features/raw.

Design:
- Todas as funções aceitam (log, cancelled, sch_analytics, sch_features) como parâmetros POSICIONAIS.
- "seguras por padrão": se faltar uma fonte, criam uma tabela vazia com colunas corretas e registram no log.
- Usam CREATE TABLE AS (DROP + CREATE) para simplicidade e compatibilidade.
- Sem dependência de CSVs: lê apenas do Postgres.

Tabelas de saída (todas em sch_analytics):
  - trend_mensal(mes date, churn_logos_pct numeric, revenue_churn numeric, grr_pct numeric, nrr_pct numeric)
  - mrr_waterfall(ordem int, etapa text, valor numeric)
  - summary_risco(nivel text, clientes int, mrr numeric, receita_em_risco numeric, churn_pct numeric, grr_pct numeric, nrr_pct numeric)
  - clusters(cliente_id text, cluster int)
  - queue_priorizada(cliente_id text, mrr numeric, risco numeric, cluster int, dias_renov int, csm text, status text)
  - renovacao_janela(janela text, clientes int, mrr_em_risco numeric)
  - nps_por_risco(risco text, nps_avg numeric, nps_min numeric, nps_max numeric, clientes int)

Fontes esperadas (em sch_features ou public):
  - sch_features.risk_scores(cliente_id, proba_churn, risco)
  - sch_features.clusters_labels(cliente_id, cluster) ou clusters_labels_scoring
  - public.dados_clientes (opcional): D_CLIENTE/cliente_id, FAT_FAIXA, UF, DS_SEGMENTO, MRR/mrr, DT_ASSINATURA_CONTRATO...
  - public.mrr (opcional): base de MRR mensal por cliente (para trend/waterfall)
  - public.renovacoes (opcional): cliente_id, dias_para_renovacao, mrr
  - public.nps_relacional (opcional): cliente_id, nps, dt

Observação:
- Se as colunas exatas diferirem, ajuste os SELECTs conforme seu dicionário.
"""

from typing import Callable, List, Tuple
from sqlalchemy import text
from ..db import engine

# ------------------------ utilidades SQL ------------------------

def _log(log: Callable[[str], None], msg: str) -> None:
    log(f"[feeds] {msg}")

def _exists(schema: str, name: str) -> bool:
    sql = """
    SELECT EXISTS(
      SELECT 1 FROM information_schema.tables WHERE table_schema=:s AND table_name=:t
      UNION ALL
      SELECT 1 FROM information_schema.views WHERE table_schema=:s AND table_name=:t
      UNION ALL
      SELECT 1 FROM pg_matviews WHERE schemaname=:s AND matviewname=:t
    )
    """
    with engine.begin() as conn:
        return bool(conn.execute(text(sql), {"s": schema, "t": name}).scalar())

def _cols_exist(schema: str, name: str, cols: List[str]) -> bool:
    sql = """
    SELECT COUNT(*) = :n
      FROM information_schema.columns
     WHERE table_schema = :s AND table_name = :t
       AND column_name = ANY(:cols)
    """
    with engine.begin() as conn:
        return bool(
            conn.execute(
                text(sql),
                {"s": schema, "t": name, "cols": cols, "n": len(cols)},
            ).scalar()
        )

def _drop_create_table(schema: str, name: str, select_sql: str) -> None:
    with engine.begin() as conn:
        conn.execute(text(f'DROP TABLE IF EXISTS "{schema}"."{name}" CASCADE'))
        conn.execute(text(f'CREATE TABLE "{schema}"."{name}" AS {select_sql}'))

def _ensure_schema(schema: str) -> None:
    with engine.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))

# ----------------------- steps de construção -----------------------

def refresh_trend_mensal(log: Callable[[str], None], cancelled: Callable[[], bool],
                         sch_analytics: str, sch_features: str) -> None:
    """
    Tabela: sch_analytics.trend_mensal
    Se public.mrr (mes, churn_logos_pct, revenue_churn, grr_pct, nrr_pct) existir -> usa.
    Caso contrário, cria tabela vazia com colunas corretas.
    """
    out = ("trend_mensal", """
      SELECT
        date_trunc('month', NOW())::date AS mes,
        0.0::numeric AS churn_logos_pct,
        0.0::numeric AS revenue_churn,
        100.0::numeric AS grr_pct,
        100.0::numeric AS nrr_pct
      WHERE FALSE
    """)
    src_schema, src_table = "public", "mrr"

    if _exists(src_schema, src_table) and _cols_exist(src_schema, src_table, ["mes", "revenue_churn"]):
        _log(log, "start trend_mensal (com base em public.mrr)")
        select_sql = f"""
        SELECT
          mes::date,
          COALESCE(churn_logos_pct, 0)::numeric        AS churn_logos_pct,
          COALESCE(revenue_churn, 0)::numeric          AS revenue_churn,
          COALESCE(grr_pct, 100)::numeric              AS grr_pct,
          COALESCE(nrr_pct, 100)::numeric              AS nrr_pct
        FROM "{src_schema}"."{src_table}"
        """
        _drop_create_table(sch_analytics, out[0], select_sql)
    else:
        _log(log, "start trend_mensal (placeholder: faltam fontes como public.mrr)")
        _drop_create_table(sch_analytics, out[0], out[1])
    _log(log, "end trend_mensal")


def refresh_mrr_waterfall(log: Callable[[str], None], cancelled: Callable[[], bool],
                          sch_analytics: str, sch_features: str) -> None:
    """
    Tabela: sch_analytics.mrr_waterfall
    Usa public.mrr se existir (espera colunas: inicio, novos, expansao, contracao, churn).
    """
    out = ("mrr_waterfall", """
      SELECT * FROM (
        VALUES
          (1, 'Início',   0::numeric),
          (2, 'Novos',    0::numeric),
          (3, 'Expansão', 0::numeric),
          (4, 'Contração',0::numeric),
          (5, 'Churn',    0::numeric),
          (6, 'Final',    0::numeric)
      ) t(ordem, etapa, valor)
      WHERE FALSE
    """)

    src_schema, src_table = "public", "mrr"
    if _exists(src_schema, src_table) and _cols_exist(src_schema, src_table, ["inicio","novos","expansao","contracao","churn"]):
        _log(log, "start mrr_waterfall (com base em public.mrr)")
        select_sql = f"""
        WITH base AS (
          SELECT
            COALESCE(inicio,0) AS inicio,
            COALESCE(novos,0) AS novos,
            COALESCE(expansao,0) AS expansao,
            COALESCE(contracao,0) AS contracao,
            COALESCE(churn,0) AS churn
          FROM "{src_schema}"."{src_table}"
          ORDER BY mes DESC
          LIMIT 1
        )
        SELECT 1 AS ordem, 'Início'   AS etapa, inicio   AS valor FROM base
        UNION ALL
        SELECT 2, 'Novos',    novos    FROM base
        UNION ALL
        SELECT 3, 'Expansão', expansao FROM base
        UNION ALL
        SELECT 4, 'Contração',contracao FROM base
        UNION ALL
        SELECT 5, 'Churn',    churn    FROM base
        UNION ALL
        SELECT 6, 'Final',    (inicio + novos + expansao - contracao - churn) FROM base
        """
        _drop_create_table(sch_analytics, out[0], select_sql)
    else:
        _log(log, "start mrr_waterfall (placeholder: falta public.mrr)")
        _drop_create_table(sch_analytics, out[0], out[1])
    _log(log, "end mrr_waterfall")


def refresh_summary_risco(log: Callable[[str], None], cancelled: Callable[[], bool],
                          sch_analytics: str, sch_features: str) -> None:
    """
    Tabela: sch_analytics.summary_risco
    Se houver public.dados_clientes (coluna mrr opcional), agrega por NIVEL de risco.
    Senão, sumariza apenas de risk_scores.
    """
    out = ("summary_risco", """
      SELECT nivel, 0::int AS clientes, 0::numeric AS mrr,
             0::numeric AS receita_em_risco, 0::numeric AS churn_pct,
             100::numeric AS grr_pct, 100::numeric AS nrr_pct
      FROM (VALUES ('Baixo'),('Médio'),('Alto')) v(nivel)
      WHERE FALSE
    """)

    has_scores = _exists(sch_features, "risk_scores")
    has_clientes = _exists("public", "dados_clientes")

    if has_scores:
        _log(log, "start summary_risco")
        if has_clientes:
            select_sql = f"""
            WITH base AS (
              SELECT
                r.cliente_id,
                r.risco,
                CASE WHEN r.risco >= 80 THEN 'Alto'
                     WHEN r.risco >= 50 THEN 'Médio'
                     ELSE 'Baixo' END AS nivel,
                COALESCE(dc.mrr, 0)::numeric AS mrr
              FROM "{sch_features}"."risk_scores" r
              LEFT JOIN "public"."dados_clientes" dc
                ON dc.d_cliente = r.cliente_id OR dc.cliente_id = r.cliente_id
            )
            SELECT
              nivel,
              COUNT(*) AS clientes,
              SUM(mrr) AS mrr,
              SUM(CASE WHEN risco >= 50 THEN mrr ELSE 0 END) AS receita_em_risco,
              0::numeric AS churn_pct,
              100::numeric AS grr_pct,
              100::numeric AS nrr_pct
            FROM base
            GROUP BY nivel
            ORDER BY CASE nivel WHEN 'Baixo' THEN 1 WHEN 'Médio' THEN 2 ELSE 3 END
            """
        else:
            select_sql = f"""
            WITH base AS (
              SELECT
                r.cliente_id,
                r.risco,
                CASE WHEN r.risco >= 80 THEN 'Alto'
                     WHEN r.risco >= 50 THEN 'Médio'
                     ELSE 'Baixo' END AS nivel
              FROM "{sch_features}"."risk_scores" r
            )
            SELECT
              nivel,
              COUNT(*) AS clientes,
              0::numeric AS mrr,
              0::numeric AS receita_em_risco,
              0::numeric AS churn_pct,
              100::numeric AS grr_pct,
              100::numeric AS nrr_pct
            FROM base
            GROUP BY nivel
            ORDER BY CASE nivel WHEN 'Baixo' THEN 1 WHEN 'Médio' THEN 2 ELSE 3 END
            """
        _drop_create_table(sch_analytics, out[0], select_sql)
    else:
        _log(log, "start summary_risco (placeholder: falta risk_scores)")
        _drop_create_table(sch_analytics, out[0], out[1])
    _log(log, "end summary_risco")


def refresh_clusters(log: Callable[[str], None], cancelled: Callable[[], bool],
                     sch_analytics: str, sch_features: str) -> None:
    """
    Tabela: sch_analytics.clusters (preferência por clusters_labels; senão clusters_labels_scoring)
    """
    out = ("clusters", "SELECT NULL::text AS cliente_id, NULL::int AS cluster WHERE FALSE")
    src = None
    if _exists(sch_features, "clusters_labels"):
        src = ("clusters_labels",)
    elif _exists(sch_features, "clusters_labels_scoring"):
        src = ("clusters_labels_scoring",)

    if src:
        _log(log, f"start clusters (fonte {sch_features}.{src[0]})")
        select_sql = f'SELECT cliente_id::text, cluster::int FROM "{sch_features}"."{src[0]}"'
        _drop_create_table(sch_analytics, out[0], select_sql)
    else:
        _log(log, "start clusters (placeholder: faltam clusters_labels*)")
        _drop_create_table(sch_analytics, out[0], out[1])
    _log(log, "end clusters")


def refresh_queue_priorizada(log: Callable[[str], None], cancelled: Callable[[], bool],
                             sch_analytics: str, sch_features: str) -> None:
    """
    Tabela: sch_analytics.queue_priorizada
    Prioriza por risco DESC; enriquece com MRR/renovação/cluster se disponível.
    """
    out = ("queue_priorizada", """
      SELECT NULL::text AS cliente_id, 0::numeric AS mrr, 0::numeric AS risco,
             NULL::int AS cluster, NULL::int AS dias_renov, NULL::text AS csm,
             'Pendente'::text AS status
      WHERE FALSE
    """)

    if not _exists(sch_features, "risk_scores"):
        _log(log, "start queue_priorizada (placeholder: falta risk_scores)")
        _drop_create_table(sch_analytics, out[0], out[1])
        _log(log, "end queue_priorizada")
        return

    has_clusters = _exists(sch_features, "clusters_labels") or _exists(sch_features, "clusters_labels_scoring")
    src_cluster = "clusters_labels" if _exists(sch_features, "clusters_labels") else "clusters_labels_scoring"
    has_clientes = _exists("public", "dados_clientes")
    has_renov = _exists("public", "renovacoes")

    _log(log, "start queue_priorizada")
    select_sql = f"""
    WITH base AS (
      SELECT r.cliente_id::text,
             COALESCE(r.risco,0)::numeric AS risco
      FROM "{sch_features}"."risk_scores" r
    ),
    enr AS (
      SELECT
        b.cliente_id,
        b.risco,
        COALESCE(dc.mrr, 0)::numeric AS mrr,
        {"cl.cluster" if has_clusters else "NULL::int"} AS cluster,
        {"rv.dias_para_renovacao" if has_renov else "NULL::int"} AS dias_renov,
        {"dc.csm" if has_clientes else "NULL::text"} AS csm
      FROM base b
      {f'LEFT JOIN \"{sch_features}\".\"{src_cluster}\" cl ON cl.cliente_id = b.cliente_id' if has_clusters else ''}
      {f'LEFT JOIN \"public\".\"renovacoes\" rv ON rv.cliente_id = b.cliente_id' if has_renov else ''}
      {f'LEFT JOIN \"public\".\"dados_clientes\" dc ON (dc.d_cliente = b.cliente_id OR dc.cliente_id = b.cliente_id)' if has_clientes else ''}
    )
    SELECT cliente_id, mrr, risco, cluster, dias_renov, csm,
           'Pendente'::text AS status
    FROM enr
    ORDER BY risco DESC, COALESCE(mrr,0) DESC
    """
    _drop_create_table(sch_analytics, out[0], select_sql)
    _log(log, "end queue_priorizada")


def refresh_renovacao_janela(log: Callable[[str], None], cancelled: Callable[[], bool],
                             sch_analytics: str, sch_features: str) -> None:
    """
    Tabela: sch_analytics.renovacao_janela
    Usa public.renovacoes + risk_scores; agrega por janelas 0–30/31–60/61–90 dias.
    """
    out = ("renovacao_janela", """
      SELECT * FROM (
        VALUES ('0-30', 0::int, 0::numeric),
               ('31-60',0::int, 0::numeric),
               ('61-90',0::int, 0::numeric)
      ) t(janela, clientes, mrr_em_risco)
      WHERE FALSE
    """)

    if _exists("public", "renovacoes") and _exists(sch_features, "risk_scores"):
        _log(log, "start renovacao_janela")
        select_sql = f"""
        WITH base AS (
          SELECT
            rv.cliente_id,
            COALESCE(rv.dias_para_renovacao,9999)::int AS dias,
            COALESCE(rv.mrr,0)::numeric AS mrr,
            COALESCE(r.risco,0)::numeric AS risco
          FROM "public"."renovacoes" rv
          LEFT JOIN "{sch_features}"."risk_scores" r
            ON r.cliente_id = rv.cliente_id
        ),
        buck AS (
          SELECT
            CASE
              WHEN dias BETWEEN 0 AND 30 THEN '0-30'
              WHEN dias BETWEEN 31 AND 60 THEN '31-60'
              WHEN dias BETWEEN 61 AND 90 THEN '61-90'
              ELSE '90+' END AS janela,
            (risco >= 50) AS em_risco,
            mrr
          FROM base
        )
        SELECT janela,
               COUNT(*) FILTER (WHERE em_risco) AS clientes,
               SUM(mrr)  FILTER (WHERE em_risco) AS mrr_em_risco
        FROM buck
        GROUP BY janela
        """
        _drop_create_table(sch_analytics, out[0], select_sql)
    else:
        _log(log, "start renovacao_janela (placeholder: faltam renovacoes/risk_scores)")
        _drop_create_table(sch_analytics, out[0], out[1])
    _log(log, "end renovacao_janela")


def refresh_nps_por_risco(log: Callable[[str], None], cancelled: Callable[[], bool],
                          sch_analytics: str, sch_features: str) -> None:
    """
    Tabela: sch_analytics.nps_por_risco
    Usa public.nps_relacional + risk_scores; agrega por faixas de risco (Baixo/Médio/Alto).
    """
    out = ("nps_por_risco", """
      SELECT * FROM (
        VALUES ('Baixo', NULL::numeric, NULL::numeric, NULL::numeric, 0::int),
               ('Médio', NULL::numeric, NULL::numeric, NULL::numeric, 0::int),
               ('Alto',  NULL::numeric, NULL::numeric, NULL::numeric, 0::int)
      ) t(risco, nps_avg, nps_min, nps_max, clientes)
      WHERE FALSE
    """)

    if _exists("public", "nps_relacional") and _exists(sch_features, "risk_scores"):
        _log(log, "start nps_por_risco")
        select_sql = f"""
        WITH base AS (
          SELECT
            r.cliente_id,
            CASE WHEN r.risco >= 80 THEN 'Alto'
                 WHEN r.risco >= 50 THEN 'Médio'
                 ELSE 'Baixo' END AS risco,
            n.nps::numeric
          FROM "{sch_features}"."risk_scores" r
          JOIN "public"."nps_relacional" n
            ON n.cliente_id = r.cliente_id
          WHERE n.nps IS NOT NULL
        )
        SELECT risco,
               AVG(nps) AS nps_avg,
               MIN(nps) AS nps_min,
               MAX(nps) AS nps_max,
               COUNT(*) AS clientes
        FROM base
        GROUP BY risco
        ORDER BY CASE risco WHEN 'Baixo' THEN 1 WHEN 'Médio' THEN 2 ELSE 3 END
        """
        _drop_create_table(sch_analytics, out[0], select_sql)
    else:
        _log(log, "start nps_por_risco (placeholder: faltam nps_relacional/risk_scores)")
        _drop_create_table(sch_analytics, out[0], out[1])
    _log(log, "end nps_por_risco")

# ---------------------- orquestração principal ----------------------

def refresh_all_stepped(log: Callable[[str], None], cancelled: Callable[[], bool],
                        sch_analytics: str, sch_features: str) -> dict:
    """
    Executa os passos na ordem, respeitando cancelamento.
    """
    _ensure_schema(sch_analytics)
    steps: List[Tuple[str, Callable[..., None]]] = [
        ("trend_mensal",      refresh_trend_mensal),
        ("mrr_waterfall",     refresh_mrr_waterfall),
        ("summary_risco",     refresh_summary_risco),
        ("clusters",          refresh_clusters),
        ("queue_priorizada",  refresh_queue_priorizada),
        ("renovacao_janela",  refresh_renovacao_janela),
        ("nps_por_risco",     refresh_nps_por_risco),
    ]

    ok, failed = [], []
    for name, fn in steps:
        if cancelled():
            _log(log, f"cancelled antes de {name}")
            break
        try:
            fn(log, cancelled, sch_analytics, sch_features)  # POSICIONAIS
            ok.append(name)
        except Exception as e:
            failed.append({"step": name, "error": str(e)})
            _log(log, f"ERRO step {name}: {e}")

    return {"status": "ok" if not failed else "partial", "ok": ok, "failed": failed}
