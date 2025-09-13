from flask import Blueprint, request, jsonify
from sqlalchemy import text
from ..db import engine
from ..services.dbtools import list_objects, preview
from ..config import settings

bp = Blueprint("dbtools", __name__)

@bp.route("/db/ping", methods=["GET"])
def ping():
    with engine.begin() as conn:
        row = conn.execute(text("SELECT current_database() AS db, current_user AS usr, now() AS now, version() AS ver")).mappings().first()
    return jsonify({
        "status":"ok",
        "current_database": row["db"],
        "current_user": row["usr"],
        "now": str(row["now"]),
        "server_version": row["ver"]
    })

@bp.route("/db/objects", methods=["GET"])
def objects():
    schema = request.args.get("schema") or settings.ANALYTICS_SCHEMA
    try:
        objs = list_objects(engine, schema)
        return jsonify({"status":"ok","schema":schema,"objects":objs})
    except Exception as e:
        return jsonify({"status":"error","schema":schema,"error":str(e)}), 500

@bp.route("/db/preview", methods=["GET"])
def preview_api():
    schema = request.args.get("schema") or settings.ANALYTICS_SCHEMA
    table  = request.args.get("table")
    limit  = int(request.args.get("limit", 5))
    if not table:
        return jsonify({"status":"error","code":"MISSING_PARAM","message":"parâmetro 'table' é obrigatório"}), 400
    try:
        res = preview(engine, schema, table, limit)
        return jsonify({"status":"ok", **res})
    except Exception as e:
        return jsonify({"status":"error","schema":schema,"table":table,"error":str(e)}), 500
