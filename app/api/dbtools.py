# app/api/dbtools.py
from __future__ import annotations
"""
dbtools.py — utilidades de banco para diagnóstico e apoio ao dashboard/ML.

Rotas:
  GET  /api/db/ping                          -> testa conexão e retorna infos
  GET  /api/db/objects?schema=...            -> lista objetos (tabela/view/MV) de um schema
  GET  /api/db/preview?table=...&limit=..    -> retorna N linhas de uma tabela/view/MV
  POST /api/db/bootstrap                     -> cria tabelas de features/ML se não existirem
"""

import re
import time
from typing import Dict, List

from flask import Blueprint, request, jsonify
from sqlalchemy import text

from ..db import engine
from ..config import settings

bp = Blueprint("dbtools", __name__)

# ------------------------ helpers básicos ------------------------

def _log(msg: str) -> None:
    print(f"[dbtools] {msg}", flush=True)

def _now_ms() -> int:
    return int(time.time() * 1000)

def _safe_dsn_info() -> Dict[str, object]:
    from sqlalchemy.engine import make_url
    url = make_url(settings.DATABASE_URL)
    q = dict(url.query) if url.query else {}
    return {
        "driver": url.drivername,
        "host":   url.host,
        "port":   url.port,
        "db":     url.database,
        "user":   url.username,
        "sslmode": q.get("sslmode"),
    }

_VALID_SCHEMA = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_VALID_NAME   = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

def _rows_to_dicts(rows):
    out = []
    for r in rows:
        try:
            out.append(dict(r._mapping))
        except AttributeError:
            try:
                out.append(dict(r))
            except Exception:
                out.append({k: v for k, v in list(getattr(r, "items", lambda: [])())})
    return out

# -------------------- catálogo (existência/listagem) --------------------

def _rel_exists(schema: str, name: str) -> bool:
    sql = """
    SELECT EXISTS(
        SELECT 1 FROM information_schema.tables
         WHERE table_schema = :s AND table_name = :t
        UNION ALL
        SELECT 1 FROM information_schema.views
         WHERE table_schema = :s AND table_name = :t
        UNION ALL
        SELECT 1 FROM pg_matviews
         WHERE schemaname = :s AND matviewname = :t
    )
    """
    with engine.begin() as conn:
        return bool(conn.execute(text(sql), {"s": schema, "t": name}).scalar())

def _list_objects(schema: str) -> List[Dict]:
    sql = """
    SELECT table_schema AS schema, table_name AS name, table_type AS kind
      FROM information_schema.tables
     WHERE table_schema = :s
    UNION ALL
    SELECT table_schema AS schema, table_name AS name, 'VIEW' AS kind
      FROM information_schema.views
     WHERE table_schema = :s
    UNION ALL
    SELECT schemaname AS schema, matviewname AS name, 'MATVIEW' AS kind
      FROM pg_matviews
     WHERE schemaname = :s
    ORDER BY kind, name
    """
    with engine.begin() as conn:
        res = conn.execute(text(sql), {"s": schema})
        rows = res.fetchall()
    return _rows_to_dicts(rows)

def _suggest_like(schema: str, like_name: str) -> List[Dict]:
    sql = """
    SELECT table_schema AS schema, table_name AS name, table_type AS kind
      FROM information_schema.tables
     WHERE table_schema = :s AND table_name ILIKE :p
    UNION ALL
    SELECT table_schema AS schema, table_name AS name, 'VIEW' AS kind
      FROM information_schema.views
     WHERE table_schema = :s AND table_name ILIKE :p
    UNION ALL
    SELECT schemaname AS schema, matviewname AS name, 'MATVIEW' AS kind
      FROM pg_matviews
     WHERE schemaname = :s AND matviewname ILIKE :p
    ORDER BY kind, name
    LIMIT 20
    """
    with engine.begin() as conn:
        res = conn.execute(text(sql), {"s": schema, "p": f"%{like_name}%"})
        rows = res.fetchall()
    return _rows_to_dicts(rows)

# ----------------------------- rotas ------------------------------

@bp.get("/db/ping")
def db_ping():
    t0 = _now_ms()
    _log("ping: iniciando teste de conexão")
    try:
        with engine.begin() as conn:
            ver  = conn.execute(text("select version()")).scalar()
            db   = conn.execute(text("select current_database()")).scalar()
            user = conn.execute(text("select current_user")).scalar()
            now  = conn.execute(text("select now()")).scalar()
        dt = _now_ms() - t0
        _log(f"ping: OK em {dt} ms (db={db}, user={user})")
        return jsonify({
            "status": "ok",
            "duration_ms": dt,
            "server_version": ver,
            "current_database": db,
            "current_user": user,
            "now": str(now),
            "dsn": _safe_dsn_info(),
        })
    except Exception as e:
        dt = _now_ms() - t0
        _log(f"ping: ERRO em {dt} ms → {e}")
        return jsonify({
            "status": "error",
            "code": "DB_PING_FAILED",
            "duration_ms": dt,
            "error": str(e),
            "dsn": _safe_dsn_info(),
        }), 500

@bp.get("/db/objects")
def db_objects():
    """
    Lista objetos de um schema (tabelas, views, materialized views).
    Uso: GET /api/db/objects?schema=public
    """
    schema = (request.args.get("schema") or settings.ANALYTICS_SCHEMA or "analytics").strip()
    if not _VALID_SCHEMA.match(schema):
        return jsonify({"status": "error", "code": "INVALID_SCHEMA", "schema": schema}), 400

    t0 = _now_ms()
    sql = """
    SELECT table_schema AS schema, table_name AS name, table_type AS kind
      FROM information_schema.tables
     WHERE table_schema = :s
    UNION ALL
    SELECT table_schema AS schema, table_name AS name, 'VIEW' AS kind
      FROM information_schema.views
     WHERE table_schema = :s
    UNION ALL
    SELECT schemaname AS schema, matviewname AS name, 'MATVIEW' AS kind
      FROM pg_matviews
     WHERE schemaname = :s
    ORDER BY kind, name
    """

    try:
        with engine.begin() as conn:
            res = conn.execute(text(sql), {"s": schema})
            rows = res.fetchall()

        # Conversão robusta para list[dict] (mata RowMapping de vez)
        objects = _rows_to_dicts(rows)

        return jsonify({
            "status": "ok",
            "schema": schema,
            "count": len(objects),
            "objects": objects,
            "duration_ms": _now_ms() - t0
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "code": "DB_OBJECTS_FAILED",
            "schema": schema,
            "error": str(e),
            "duration_ms": _now_ms() - t0
        }), 500




@bp.get("/db/preview")
def db_preview():
    """
    Retorna até `limit` registros de uma tabela/view/MV.

    Params:
      table  = nome (aceita c/ schema: ex. public.minha_tabela)
      limit  = 1..1000 (default 10)
      schema = (opcional) força schema quando 'table' vier sem schema
    """
    t0 = _now_ms()
    raw_t = (request.args.get("table") or "").strip()
    if not raw_t:
        return jsonify({
            "status": "error",
            "code": "MISSING_PARAM",
            "message": "Parâmetro 'table' é obrigatório. Ex: ?table=analytics.queue_priorizada&limit=10"
        }), 400

    try:
        limit = int(request.args.get("limit", "10"))
    except ValueError:
        limit = 10
    limit = max(1, min(limit, 1000))

    schema_override = (request.args.get("schema") or "").strip()
    if "." in raw_t:
        schema, name = raw_t.split(".", 1)
    else:
        if schema_override:
            schema, name = schema_override, raw_t
        else:
            pref = settings.ANALYTICS_SCHEMA or "analytics"
            fall = settings.FEATURES_SCHEMA  or "public"
            schema, name = pref, raw_t
            if not _rel_exists(pref, raw_t) and _rel_exists(fall, raw_t):
                schema, name = fall, raw_t

    if not _VALID_SCHEMA.match(schema) or not _VALID_NAME.match(name):
        return jsonify({
            "status": "error",
            "code": "INVALID_IDENTIFIER",
            "message": "Identificador inválido. Use letras, números e '_', começando por letra/_.",
            "received": f"{schema}.{name}"
        }), 400

    _log(f"preview: tabela={schema}.{name} limit={limit} ...")
    try:
        with engine.begin() as conn:
            if not _rel_exists(schema, name):
                suggestions = _suggest_like(schema, name)  # list[dict]
                dt = _now_ms() - t0
                _log(f"preview: NAO ENCONTRADA {schema}.{name} ({dt} ms)")
                return jsonify({
                    "status":"error",
                    "code":"TABLE_NOT_FOUND",
                    "message": f"Tabela/visão '{schema}.{name}' não existe (schema={schema}).",
                    "duration_ms": dt,
                    "dsn": _safe_dsn_info(),
                    "suggestions": suggestions
                }), 404

            res = conn.execute(
                text(f'SELECT * FROM "{schema}"."{name}" LIMIT :lim'),
                {"lim": limit}
            )
            data = _rows_to_dicts(res.fetchall())  # ← conversão garantida

            if data:
                cols = list(data[0].keys())
            else:
                res_cols = conn.execute(text("""
                    SELECT column_name
                      FROM information_schema.columns
                     WHERE table_schema = :s AND table_name = :t
                     ORDER BY ordinal_position
                """), {"s": schema, "t": name})
                cols = [row[0] for row in res_cols.fetchall()]

        dt = _now_ms() - t0
        _log(f"preview: OK {schema}.{name} ({len(data)} linhas) em {dt} ms")
        return jsonify({
            "status": "ok",
            "duration_ms": dt,
            "table": f"{schema}.{name}",
            "columns": cols,
            "rows": len(data),
            "data": data
        })
    except Exception as e:
        dt = _now_ms() - t0
        _log(f"preview: ERRO {schema}.{name} em {dt} ms → {e}")
        return jsonify({
            "status": "error",
            "code": "DB_PREVIEW_FAILED",
            "duration_ms": dt,
            "table": f"{schema}.{name}",
            "error": str(e)
        }), 500

# ------------------------- bootstrap (tabelas) -------------------------

def _ddl_map(schema: str) -> Dict[str, List[str]]:
    SCH = schema
    return {
        "risk_scores": [
            f"""CREATE TABLE {SCH}.risk_scores(
                    cliente_id   text PRIMARY KEY,
                    proba_churn  double precision,
                    risco        double precision,
                    updated_at   timestamptz DEFAULT now()
                )"""
        ],
        "clusters_labels": [
            f"""CREATE TABLE {SCH}.clusters_labels(
                    cliente_id   text PRIMARY KEY,
                    cluster      integer,
                    updated_at   timestamptz DEFAULT now()
                )"""
        ],
        "clusters_labels_scoring": [
            f"""CREATE TABLE {SCH}.clusters_labels_scoring(
                    cliente_id   text PRIMARY KEY,
                    cluster      integer,
                    updated_at   timestamptz DEFAULT now()
                )"""
        ],
        "features_churn": [
            f"""CREATE TABLE {SCH}.features_churn(
                    cliente_id        text,
                    y                 integer,
                    feat_uso_60d      double precision,
                    feat_tickets_30d  double precision,
                    feat_nps_min      double precision,
                    feat_mrr          numeric,
                    ts                timestamptz DEFAULT now()
                )""",
            f"CREATE INDEX IF NOT EXISTS ix_features_churn_cliente ON {SCH}.features_churn(cliente_id)"
        ],
        "features_scoring": [
            f"""CREATE TABLE {SCH}.features_scoring(
                    cliente_id        text,
                    feat_uso_60d      double precision,
                    feat_tickets_30d  double precision,
                    feat_nps_min      double precision,
                    feat_mrr          numeric,
                    ts                timestamptz DEFAULT now()
                )""",
            f"CREATE INDEX IF NOT EXISTS ix_features_scoring_cliente ON {SCH}.features_scoring(cliente_id)"
        ],
        "features_cluster": [
            f"""CREATE TABLE {SCH}.features_cluster(
                    cliente_id        text,
                    feat_uso_90d      double precision,
                    feat_tickets      double precision,
                    feat_mrr          numeric,
                    feat_nps          double precision,
                    ts                timestamptz DEFAULT now()
                )""",
            f"CREATE INDEX IF NOT EXISTS ix_features_cluster_cliente ON {SCH}.features_cluster(cliente_id)"
        ],
        "features_cluster_scoring": [
            f"""CREATE TABLE {SCH}.features_cluster_scoring(
                    cliente_id        text,
                    feat_uso_90d      double precision,
                    feat_tickets      double precision,
                    feat_mrr          numeric,
                    feat_nps          double precision,
                    ts                timestamptz DEFAULT now()
                )""",
            f"CREATE INDEX IF NOT EXISTS ix_features_cluster_scoring_cliente ON {SCH}.features_cluster_scoring(cliente_id)"
        ],
    }

@bp.post("/db/bootstrap")
def db_bootstrap():
    t0 = time.perf_counter()
    body = (request.get_json(silent=True) or {})
    schema = (body.get("schema") or settings.FEATURES_SCHEMA or "public").strip()
    tables_req = body.get("tables")
    force = bool(body.get("force", False))

    if not _VALID_SCHEMA.match(schema):
        return jsonify({
            "status": "error",
            "code": "INVALID_SCHEMA",
            "message": "Schema inválido.",
            "received": schema
        }), 400

    ddls = _ddl_map(schema)
    allowed = list(ddls.keys())
    if tables_req:
        bad = [t for t in tables_req if t not in ddls]
        if bad:
            return jsonify({
                "status": "error",
                "code": "UNKNOWN_TABLES",
                "message": "Alguns nomes não são suportados por este bootstrap.",
                "unknown": bad, "allowed": allowed
            }), 400
        wanted = tables_req
    else:
        wanted = allowed

    created: List[str] = []
    skipped: List[str] = []
    dropped: List[str] = []
    errors:  List[Dict[str, str]] = []

    with engine.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
        for name in wanted:
            full = f"{schema}.{name}"
            try:
                exists = _rel_exists(schema, name)
                if exists and force:
                    conn.execute(text(f'DROP TABLE IF EXISTS "{schema}"."{name}" CASCADE'))
                    dropped.append(full)
                    exists = False
                if not exists:
                    for stmt in ddls[name]:
                        conn.execute(text(stmt))
                    created.append(full)
                else:
                    skipped.append(full)
            except Exception as e:
                errors.append({"table": full, "error": str(e)})

    dt = round(time.perf_counter() - t0, 3)
    _log(f"bootstrap: schema={schema} created={len(created)} skipped={len(skipped)} dropped={len(dropped)} errors={len(errors)} ({dt}s)")
    return jsonify({
        "status": "ok" if not errors else "partial",
        "schema": schema,
        "duration_s": dt,
        "created": created,
        "skipped": skipped,
        "dropped": dropped,
        "errors": errors,
        "allowed": allowed
    }), (200 if not errors else 207)
