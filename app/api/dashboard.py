# app/api/dashboard.py
from flask import Blueprint, jsonify
from sqlalchemy import text
from ..db import engine
from ..config import settings

bp = Blueprint("dashboard", __name__)
SCH = settings.ANALYTICS_SCHEMA

def q(sql: str):
    with engine.begin() as conn:
        return [dict(r) for r in conn.execute(text(sql)).mappings().all()]

@bp.get("/trend_mensal")
def trend_mensal():
    return jsonify(q(f"""
        SELECT mes, mes_ord, churn_rate AS "churnRate", rev_churn AS "revChurn", grr, nrr
        FROM {SCH}.trend_mensal
        ORDER BY mes
    """))

@bp.get("/mrr_waterfall")
def mrr_waterfall():
    return jsonify(q(f"SELECT ordem, etapa, valor FROM {SCH}.mrr_waterfall ORDER BY ordem"))

@bp.get("/summary_risco")
def summary_risco():
    return jsonify(q(f"""
        SELECT dim, cat, baixo, medio, alto, mrr_baixo, mrr_medio, mrr_alto
        FROM {SCH}.summary_risco
        ORDER BY dim, cat
    """))

@bp.get("/renovacao_janela")
def renovacao_janela():
    return jsonify(q(f"""
        SELECT ordem, janela, mrr, clientes
        FROM {SCH}.renovacao_janela
        ORDER BY ordem
    """))

@bp.get("/queue_priorizada")
def queue_priorizada():
    return jsonify(q(f"""
        SELECT id, cliente_id, cliente, mrr, risco, cluster, renovacao,
               uso30, tickets30, sla, nps, motivos, playbook, dono,
               segmento, uf, faixa
        FROM {SCH}.queue_priorizada
        ORDER BY (risco * COALESCE(mrr,0)) DESC
        LIMIT 500
    """))

@bp.get("/clusters")
def clusters():
    return jsonify(q(f"""
        SELECT id, cliente_id, cliente, risco, mrr, cluster, renovacao
        FROM {SCH}.clusters
        ORDER BY risco DESC, mrr DESC
        LIMIT 500
    """))

@bp.get("/nps_por_risco")
def nps_por_risco():
    return jsonify(q(f"""
        SELECT risco, nps
        FROM {SCH}.nps_por_risco
        ORDER BY CASE risco WHEN 'Baixo' THEN 1 WHEN 'Médio' THEN 2 ELSE 3 END
    """))
