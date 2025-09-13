# app/api/churn.py
from flask import Blueprint, request, jsonify
from flask_cors import cross_origin
import pandas as pd
import json
from app.db import engine  # mantém sua importação original

bp = Blueprint("churn", __name__, url_prefix="/api/churn")

# Util: serialização segura (evita problemas com Decimal/NaN no jsonify)
def to_json_records(df: pd.DataFrame):
    if df is None or df.empty:
        return []
    # to_json lida com Decimal/NaN; depois carregamos em dict
    return json.loads(df.to_json(orient="records"))

def q(sql: str, params=None) -> list[dict]:
    df = pd.read_sql(sql, engine, params=params)
    return to_json_records(df)

@bp.get("/kpis")
@cross_origin()
def kpis():
    """
    Retorna o último snapshot de KPIs (se existir).
    Tabela: analytics.kpis_summary
    """
    sql = """
      SELECT
        dt_ref,
        churn_logos_pct,
        revenue_churn,
        grr_pct,
        nrr_pct,
        receita_em_risco,
        clientes_em_risco,
        save_rate_pct
      FROM analytics.kpis_summary
      ORDER BY dt_ref DESC
      LIMIT 1
    """
    rows = q(sql)
    return jsonify(rows[0] if rows else {}), 200

@bp.get("/waterfall")
@cross_origin()
def waterfall():
    """
    MRR Waterfall
    Tabela: analytics.mrr_waterfall (ordem, etapa, valor)
    """
    sql = """
      SELECT
        COALESCE(ordem, 0) AS ordem,
        etapa,
        valor::numeric AS valor
      FROM analytics.mrr_waterfall
      ORDER BY ordem NULLS LAST, etapa
    """
    return jsonify(q(sql)), 200

@bp.get("/trend")
@cross_origin()
def trend():
    """
    Tendência mensal
    Tabela: analytics.trend_mensal
    Mapeia para o formato esperado pelo front:
      mes (string), churnRate, revChurn, grr, nrr
    """
    sql = """
      SELECT
        mes::date AS mes,
        churn_logos_pct::numeric AS "churnRate",
        revenue_churn::numeric    AS "revChurn",
        grr_pct::numeric          AS "grr",
        nrr_pct::numeric          AS "nrr"
      FROM analytics.trend_mensal
      ORDER BY mes
    """
    df = pd.read_sql(sql, engine)
    if not df.empty:
        # XAxis do Recharts está como string; vamos formatar como YYYY-MM
        df["mes"] = pd.to_datetime(df["mes"]).dt.strftime("%Y-%m")
    return jsonify(to_json_records(df)), 200

@bp.get("/summary")
@cross_origin()
def summary():
    """
    Distribuição do risco por dimensão.
    Parâmetro: dim = segmento | uf | faixa
    Saída no formato:
      [{ cat, baixo, medio, alto, mrr_baixo, mrr_medio, mrr_alto }, ...]
    Usa: analytics.features_churn + analytics.risk_scores
    """
    dim = (request.args.get("dim") or "").strip().lower()
    # validação forte do nome da coluna a ser injetado
    dim_map = {
        "segmento": "segmento",
        "uf": "uf",
        "faixa": "fat_faixa",  # "faixa" no front => "fat_faixa" no DB
    }
    col = dim_map.get(dim)
    if not col:
        return jsonify({"error": "parâmetro 'dim' inválido"}), 400

    # NOTA: o nome da coluna é injetado **apenas** após validação whitelisted
    sql = f"""
      WITH base AS (
        SELECT
          COALESCE(f.{col}, 'Sem Informação') AS cat,
          CASE
            WHEN rs.risk_score >= 70 THEN 'Alto'
            WHEN rs.risk_score >= 40 THEN 'Médio'
            ELSE 'Baixo'
          END AS risco,
          COALESCE(f.mrr, 0)::numeric AS mrr
        FROM analytics.features_churn f
        JOIN analytics.risk_scores rs USING (cd_cliente)
      )
      SELECT
        cat,
        SUM(CASE WHEN risco='Baixo' THEN 1 ELSE 0 END)::int          AS baixo,
        SUM(CASE WHEN risco='Médio' THEN 1 ELSE 0 END)::int          AS medio,
        SUM(CASE WHEN risco='Alto'  THEN 1 ELSE 0 END)::int          AS alto,
        SUM(CASE WHEN risco='Baixo' THEN mrr ELSE 0 END)::numeric    AS mrr_baixo,
        SUM(CASE WHEN risco='Médio' THEN mrr ELSE 0 END)::numeric    AS mrr_medio,
        SUM(CASE WHEN risco='Alto'  THEN mrr ELSE 0 END)::numeric    AS mrr_alto
      FROM base
      GROUP BY cat
      ORDER BY cat
    """
    return jsonify(q(sql)), 200

@bp.get("/queue")
@cross_origin()
def queue():
    """
    Fila priorizada — compatível com o front.
    Tabela principal: analytics.queue_priorizada
    Enriquecimento: trusted.dados_clientes (segmento/uf/fat_faixa)
    Mapeia para:
      id, cliente, mrr, risco, cluster, renovacao, uso30, tickets30, nps,
      playbook, dono, segmento, uf, faixa
    """
    sql = """
      SELECT
        qp.prioridade::int                AS id,
        qp.cd_cliente::text               AS cliente,           -- front exibe 'cliente'; usamos o código
        qp.mrr::numeric                   AS mrr,
        qp.risk_score::numeric            AS risco,
        qp.risk_cluster::text             AS cluster,
        qp.dias_para_renovacao::int       AS renovacao,
        qp.uso_30d::numeric               AS uso30,
        qp.tickets_30d::int               AS tickets30,
        qp.nps_med::numeric               AS nps,
        qp.playbook_recomendado::text     AS playbook,
        NULL::text                        AS dono,              -- não temos 'dono' no schema
        COALESCE(dc.ds_segmento,'Sem Informação')::text AS segmento,
        COALESCE(dc.uf::text,'')          AS uf,
        COALESCE(dc.fat_faixa,'Sem Informação')::text AS faixa
      FROM analytics.queue_priorizada qp
      LEFT JOIN trusted.dados_clientes dc USING (cd_cliente)
      ORDER BY id
    """
    return jsonify(q(sql)), 200

@bp.get("/nps_risco")
@cross_origin()
def nps_risco():
    """
    NPS por risco — analytics.nps_por_risco
    Mapeia para: [{ risco, nps }]
    """
    sql = """
      SELECT
        risco::text AS risco,
        nps_med::numeric AS nps
      FROM analytics.nps_por_risco
      ORDER BY risco_ord 
    """
    return jsonify(q(sql)), 200

@bp.get("/renovacao")
@cross_origin()
def renovacao():
    """
    Janela de renovação — analytics.renovacao_janela
    Mapeia para: [{ janela, mrr, clientes }]
    """
    sql = """
      SELECT
        janela::text AS janela,
        mrr_total::numeric AS mrr,
        clientes::int AS clientes
      FROM analytics.renovacao_janela
      ORDER BY CASE
        WHEN janela IN ('0–30','0-30')   THEN 1
        WHEN janela IN ('31–60','31-60') THEN 2
        ELSE 3
      END
    """
    return jsonify(q(sql)), 200
