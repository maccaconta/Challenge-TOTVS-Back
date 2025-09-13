from sqlalchemy import text
from sqlalchemy.engine import Engine
import time
import pandas as pd

def call_sp(engine: Engine, schema: str, proc: str, params: dict | None = None) -> dict:
    t0 = time.time()
    pname = f'{schema}.{proc}'
    bind = params or {}
    placeholders = "(" + ", ".join([f":{k}" for k in bind]) + ")" if bind else "()"
    sql = text(f"CALL {pname}{placeholders}")
    with engine.begin() as conn:
        conn.execute(sql, bind)
    return {"proc": pname, "params": bind, "status": "ok", "duration_s": round(time.time()-t0, 3)}

def list_objects(engine: Engine, schema: str) -> list[dict]:
    sql = text("""
        SELECT table_schema AS schema, table_name AS name, table_type AS kind
        FROM information_schema.tables
        WHERE table_schema = :schema
        ORDER BY 1,2
    """)
    with engine.begin() as conn:
        rows = conn.execute(sql, {"schema": schema}).mappings().all()
    return [dict(r) for r in rows]

def preview(engine: Engine, schema: str, table: str, limit: int = 5) -> dict:
    q = text(f'SELECT * FROM "{schema}"."{table}" LIMIT :limit')
    with engine.begin() as conn:
        rows = conn.execute(q, {"limit": limit}).mappings().all()
    return {"schema": schema, "table": table, "rows": [dict(r) for r in rows]}

def query_df(engine: Engine, sql: str, params: dict | None = None) -> pd.DataFrame:
    return pd.read_sql_query(sql, engine, params=params or {})


# app/services/dbtools.py (ADICIONAR)

from sqlalchemy import text
import pandas as pd

def exec_sql(engine, sql, params=None):
    """
    Executa um statement SQL (INSERT/UPDATE/DELETE/CALL...) dentro de uma transação.
    Retorna rowcount quando disponível.
    """
    with engine.begin() as conn:
        stmt = text(sql) if isinstance(sql, str) else sql
        res = conn.execute(stmt, params or {})
        try:
            return res.rowcount
        except Exception:
            return None

def query_df(engine, sql, params=None):
    """
    (garantia) Retorna DataFrame a partir de um SELECT.
    Se já existir no arquivo, mantenha sua versão e ignore esta.
    """
    return pd.read_sql_query(sql, engine, params=params or {})
