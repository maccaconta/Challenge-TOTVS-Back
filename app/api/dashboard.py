from flask import Blueprint, jsonify
from sqlalchemy import text
from ..db import engine
from ..config import settings

bp = Blueprint("dashboard", __name__)
SCH = settings.ANALYTICS_SCHEMA

def q(sql: str, params: dict | None = None):
    with engine.begin() as conn:
        rows = conn.execute(text(sql), params or {}).mappings().all()
    return [dict(r) for r in rows]

@bp.route("/series/trend", methods=["GET"])
def trend():
    return jsonify(q(f'SELECT * FROM "{SCH}"."trend_mensal" ORDER BY mes'))

@bp.route("/series/waterfall", methods=["GET"])
def waterfall():
    return jsonify(q(f'SELECT * FROM "{SCH}"."mrr_waterfall" ORDER BY ordem'))

@bp.route("/series/summary", methods=["GET"])
def summary():
    return jsonify(q(f'SELECT * FROM "{SCH}"."summary_risco"'))

@bp.route("/series/queue", methods=["GET"])
def queue():
    return jsonify(q(f'SELECT * FROM "{SCH}"."queue_priorizada" ORDER BY prioridade, risk_score DESC LIMIT 500'))

@bp.route("/series/nps_risco", methods=["GET"])
def nps_risco():
    return jsonify(q(f'SELECT * FROM "{SCH}"."nps_por_risco" ORDER BY risco_ord'))
