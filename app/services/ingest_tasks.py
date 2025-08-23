# app/services/ingest_tasks.py
from __future__ import annotations
import os
import polars as pl
from typing import Dict, Any, List, Tuple
from .datasources import ensure_cliente_id
from .parse_br import coerce_br_numbers, parse_dates_br
from .etl import write_staging, load_dados_clientes, load_tickets, load_contratacoes12m, load_historico, load_mrr, load_nps_relacional, load_nps_transacionais, load_telemetria
from ..config import settings

def guess_table_from_filename(fname: str) -> str | None:
    base = os.path.basename(fname).lower()
    if base == "dados_clientes.csv":                  return "stg_dados_clientes"
    if base == "tickets.csv":                         return "stg_tickets"
    if base == "contratacoes_ultimos_12_meses.csv":   return "stg_contratacoes12m"
    if base == "historico.csv":                       return "stg_historico"
    if base == "mrr.csv":                             return "stg_mrr"
    if base == "nps_relacional.csv":                  return "stg_nps_relacional"
    if base.startswith("nps_transacional_"):          return "stg_nps_transacionais"
    if base.startswith("telemetria_"):                return "stg_telemetria"
    return None

def guess_separator(abs_path: str, default=";") -> str:
    try:
        with open(abs_path, "r", encoding="utf8", errors="ignore") as f:
            head = f.read(2048)
        counts = { ";": head.count(";"), ",": head.count(","), "\t": head.count("\t") }
        sep = max(counts, key=counts.get)
        return sep if counts[sep] > 0 else default
    except Exception:
        return default

def task_ingest_by_name(filename: str, table: str | None = None, separator: str | None = None, replace: bool = True) -> Dict[str, Any]:
    base = os.path.abspath(settings.CSV_DIR)
    abs_path = os.path.abspath(os.path.join(settings.CSV_DIR, filename))
    if not abs_path.startswith(base):
        raise ValueError("filename fora de CSV_DIR")
    if not (os.path.exists(abs_path) and os.path.getsize(abs_path) > 0):
        raise FileNotFoundError(abs_path)
    table = table or guess_table_from_filename(filename)
    if not table:
        raise ValueError("não foi possível inferir a tabela destino; informe 'table'")
    sep = separator or ("," if filename.lower().startswith("telemetria_") else guess_separator(abs_path, default=";"))

    df = pl.read_csv(
        abs_path,
        separator=sep,
        quote_char='"',
        ignore_errors=True,
        infer_schema_length=0,
        null_values=["", "NA", "NaN", "null", "NULL"],
        encoding="utf8",
    )
    df = coerce_br_numbers(df)
    df = parse_dates_br(df)
    df = ensure_cliente_id(df)

    rows = write_staging(table, df, replace=replace)
    return {"file": filename, "table": table, "separator": sep, "rows_ingested": rows, "replace": replace}

def task_run_all(replace: bool = True) -> Dict[str, Any]:
    steps: List[Tuple[str, int]] = []
    steps.append(("stg_dados_clientes",    load_dados_clientes(replace=replace)))
    steps.append(("stg_tickets",          load_tickets(replace=replace)))
    steps.append(("stg_contratacoes12m",  load_contratacoes12m(replace=replace)))
    steps.append(("stg_historico",        load_historico(replace=replace)))
    steps.append(("stg_mrr",              load_mrr(replace=replace)))
    steps.append(("stg_nps_relacional",   load_nps_relacional(replace=replace)))
    steps.append(("stg_nps_transacionais",load_nps_transacionais(replace=replace)))
    steps.append(("stg_telemetria",       load_telemetria(replace=replace)))
    total = sum(n for _, n in steps if isinstance(n, int) and n > 0)
    return {"replace": replace, "total_rows": total, "steps": [{"table": t, "rows": n} for t, n in steps]}
