# app/api/churn.py
from flask import Blueprint, request, jsonify
from flask_cors import cross_origin
import pandas as pd
import json
from app.db import engine  # mantém sua importação original
import numpy as np
import math

bp = Blueprint("churn", __name__, url_prefix="/api/churn")

def _to_num(v, default, minv=None, maxv=None, as_int=False):
    try:
        n = float(v)
        if not math.isfinite(n):
            n = float(default)
    except Exception:
        n = float(default)
    if minv is not None:
        n = max(minv, n)
    if maxv is not None:
        n = min(maxv, n)
    return int(n) if as_int else n

def _to_builtin(v):
    # converte tipos numpy -> tipos Python nativos
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, (np.ndarray,)):
        return v.tolist()
    return v

def _rows_to_builtin(rows):
    # rows pode ser lista de dicts (via pandas .to_dict) ou lista de Row
    out = []
    for r in rows:
        # suportar tanto dict quanto objeto com _mapping (SQLAlchemy Row)
        if hasattr(r, "_mapping"):
            r = dict(r._mapping)
        out.append({k: _to_builtin(v) for k, v in dict(r).items()})
    return out



# Util: serialização segura (evita problemas com Decimal/NaN no jsonify)
def to_json_records(df: pd.DataFrame):
    if df is None or df.empty:
        return []
    # to_json lida com Decimal/NaN; depois carregamos em dict
    return json.loads(df.to_json(orient="records"))

def q(sql: str, params=None) -> list[dict]:
    df = pd.read_sql(sql, engine, params=params)
    return to_json_records(df)

# Util: obter limit e offset dos parâmetros da query
def get_pagination_params():
    default_limit = 50  # Alterado para 50
    limit = min(int(request.args.get("limit", default_limit)), 1000)  # Máximo 1000 para evitar abuso
    offset = max(int(request.args.get("offset", 0)), 0)  # Evita offset negativo
    return limit, offset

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

    print(f"--------- Inicio api waterfall ")

    limit, offset = get_pagination_params()
    sql = """
      SELECT
        COALESCE(ordem, 0) AS ordem,
        etapa,
        valor::numeric AS valor
      FROM analytics.mrr_waterfall
      ORDER BY ordem NULLS LAST, etapa
      LIMIT %s OFFSET %s
    """

    print(f"********* Fim api waterfall ")


    return jsonify(q(sql, params=(limit, offset))), 200

@bp.get("/trend")
@cross_origin()
def trend():
    """
    Tendência mensal
    Tabela: analytics.trend_mensal
    Mapeia para o formato esperado pelo front:
      mes (string), churnRate, revChurn, grr, nrr
    """

    print(f"--------- Inicio api trend ")



    limit, offset = get_pagination_params()
    sql = """
      SELECT
        mes::date AS mes,
        churn_logos_pct::numeric AS "churnRate",
        revenue_churn::numeric    AS "revChurn",
        grr_pct::numeric          AS "grr",
        nrr_pct::numeric          AS "nrr"
      FROM analytics.trend_mensal
      ORDER BY mes
      LIMIT %s OFFSET %s
    """
    df = pd.read_sql(sql, engine, params=(limit, offset))
    if not df.empty:
        # XAxis do Recharts está como string; vamos formatar como YYYY-MM
        df["mes"] = pd.to_datetime(df["mes"]).dt.strftime("%Y-%m")

    print("************ Fim Api trend")

    return jsonify(to_json_records(df)), 200

@bp.get("/summary")
@cross_origin()
def summary():
    """
    Parâmetro: dim = segmento | uf | faixa
    Saída no formato:
      [{ cat, baixo, medio, alto, mrr_baixo, mrr_medio, mrr_alto }, ...]
    Usa: analytics.features_churn + analytics.risk_scores
    """

    print(f"--------- Inicio api summary ")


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

    limit, offset = get_pagination_params()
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
      LIMIT %s OFFSET %s
    """

    print(f"******* Fim api summary: Limite {limit} Offset {offset} ")

    return jsonify(q(sql, params=(limit, offset))), 200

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
    print(f"--------- Inicio  Store Procedure QUEUE")

    limit, offset = get_pagination_params()
    risco_min = _to_num(request.args.get("risco_min", 0), 0, 0, 100)
    risco_max = _to_num(request.args.get("risco_max", 100), 100, 0, 100)
    mrr_min = _to_num(request.args.get("mrr_min", 0), 0, 0, 999_999_999)
    mrr_max = _to_num(request.args.get("mrr_max", 999_999_999), 999_999_999, 0, 999_999_999)
    ren_min = _to_num(request.args.get("renovacao_min", 0), 0, 0, 3650, as_int=True)
    ren_max = _to_num(request.args.get("renovacao_max", 3650), 3650, 0, 3650, as_int=True)
    uf = request.args.get("uf", None)

    where_clauses = []
    params = [risco_min, risco_max, mrr_min, mrr_max, ren_min, ren_max]
    where_clauses.append("qp.risk_score >= %s AND qp.risk_score <= %s")
    where_clauses.append("qp.mrr >= %s AND qp.mrr <= %s")
    where_clauses.append("qp.dias_para_renovacao >= %s AND qp.dias_para_renovacao <= %s")
    if uf and uf != "Todas":
        where_clauses.append("dc.uf = %s")
        params.append(uf)

    where_sql = " WHERE " + " AND ".join(where_clauses) if where_clauses else ""

    # Consulta de contagem total
    count_sql = f"""
      SELECT COUNT(*)
      FROM analytics.queue_priorizada qp
      LEFT JOIN trusted.dados_clientes dc USING (cd_cliente)
      {where_sql}
    """
    total = pd.read_sql(count_sql, engine, params=tuple(params)).iloc[0, 0]

    # Consulta principal
    sql = f"""
      SELECT
        qp.cd_cliente::text               AS id,
        qp.cd_cliente::text               AS cliente,
        qp.mrr::numeric                   AS mrr,
        qp.risk_score::numeric            AS risco,
        qp.risk_cluster::text             AS cluster,
        qp.dias_para_renovacao::int       AS renovacao,
        qp.uso_30d::numeric               AS uso30,
        qp.tickets_30d::int               AS tickets30,
        qp.nps_med::numeric               AS nps,
        qp.playbook_recomendado::text     AS playbook,
        NULL::text                        AS dono,
        COALESCE(dc.ds_segmento,'Sem Informação')::text AS segmento,
        COALESCE(dc.uf::text,'')          AS uf,
        COALESCE(dc.fat_faixa,'Sem Informação')::text AS faixa
      FROM analytics.queue_priorizada qp
      LEFT JOIN trusted.dados_clientes dc USING (cd_cliente)
      {where_sql}
      ORDER BY qp.risk_score * qp.mrr DESC
      LIMIT %s OFFSET %s
    """
    params += [limit, offset]
    items = q(sql, params=tuple(params))
    items_py = _rows_to_builtin(items)  # <- lista de dicts 100% serializável
    total_py = int(total) if not isinstance(total, int) else total

    print(f"--------- Fim Store Procedure QUEUE Linha Total {total}")

    return jsonify({"items": items, "total": total}), 200

@bp.get("/nps_risco")
@cross_origin()
def nps_risco():
    """
    NPS por risco — analytics.nps_por_risco
    Mapeia para: [{ risco, nps }]
    """

    print(f"--------- Inicio api nps_risco ")

    limit, offset = get_pagination_params()
    sql = """
      SELECT
        risco::text AS risco,
        nps_med::numeric AS nps
      FROM analytics.nps_por_risco
      ORDER BY risco_ord
      LIMIT %s OFFSET %s
    """

    print(f"--------- Fim api nps_risco ")

    return jsonify(q(sql, params=(limit, offset))), 200

@bp.get("/renovacao")
@cross_origin()
def renovacao():
    """
    Janela de renovação — analytics.renovacao_janela
    Mapeia para: [{ janela, mrr, clientes }]
    """

    print(f"--------- Inicio API  renovacao ")
    limit, offset = get_pagination_params()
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
      LIMIT %s OFFSET %s
    """

    print(f"--------- Fim Api renovacao ")


    return jsonify(q(sql, params=(limit, offset))), 200