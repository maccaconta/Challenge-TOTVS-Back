from __future__ import annotations
"""
ml.py — Treino e Predição de:
  - Churn (LogisticRegression)
  - Clusters (KMeans)

Le/Escreve em FEATURES_SCHEMA (padrão: 'public'), com possibilidade de override por parâmetro.

Saídas:
  public.risk_scores(cliente_id, proba_churn, risco, updated_at)
  public.clusters_labels(cliente_id, cluster, updated_at)
  public.clusters_labels_scoring(cliente_id, cluster, updated_at)
"""

from typing import Callable, Dict, List
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import text

from ..config import settings
from ..db import engine
from .model_store import save_model, load_model

# ---------------------------- helpers ----------------------------

def _table_exists(fullname: str) -> bool:
    with engine.begin() as conn:
        return bool(conn.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": fullname}).scalar())

def _numeric_feature_cols(df: pd.DataFrame, drop: List[str]) -> List[str]:
    cols = []
    for c in df.columns:
        if c in drop:
            continue
        try:
            if pd.api.types.is_numeric_dtype(df[c]):
                cols.append(c)
        except Exception:
            pass
    return cols

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

# ----------------------------- CHURN -----------------------------

def train_churn_model(
    log: Callable[[str], None],
    *,
    model_name: str = "churn_model.pkl",
    features_schema: str | None = None
) -> Dict[str, float | str]:
    FSCH = (features_schema or settings.FEATURES_SCHEMA or "public").strip()
    src = f"{FSCH}.features_churn"
    if not _table_exists(src):
        raise RuntimeError(f"Tabela '{src}' não encontrada. Gere as features de treino de churn.")

    log(f"[ml.churn] lendo {src} ...")
    df = pd.read_sql(f'SELECT * FROM "{FSCH}"."features_churn"', engine)
    if df.empty:
        raise RuntimeError(f"Tabela '{src}' está vazia.")

    if "y" not in df.columns:
        raise RuntimeError("Coluna 'y' ausente em features_churn.")
    if "cliente_id" not in df.columns:
        raise RuntimeError("Coluna 'cliente_id' ausente em features_churn.")

    y = df["y"].astype(int).values
    feat_cols = _numeric_feature_cols(df, drop=["cliente_id", "y"])
    if not feat_cols:
        raise RuntimeError("Nenhuma coluna numérica de feature encontrada.")

    X = df[feat_cols].fillna(0.0).values

    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import roc_auc_score

    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    log("[ml.churn] treinando LogisticRegression ...")
    model = LogisticRegression(max_iter=300)
    model.fit(Xtr, ytr)
    auc = roc_auc_score(yte, model.predict_proba(Xte)[:, 1])

    payload = {"sk": model, "cols": feat_cols, "schema": FSCH, "trained_at": _now_iso()}
    path = save_model(payload, model_name)
    log(f"[ml.churn] AUC(val)={auc:.3f} salvo em {path}")
    return {"auc": float(auc), "model_path": path}


def predict_churn_model(
    log: Callable[[str], None],
    *,
    model_name: str = "churn_model.pkl",
    features_schema: str | None = None
) -> Dict[str, int]:
    FSCH = (features_schema or settings.FEATURES_SCHEMA or "public").strip()
    src = f"{FSCH}.features_scoring"
    if not _table_exists(src):
        raise RuntimeError(f"Tabela '{src}' não encontrada. Gere as features de scoring de churn.")

    m = load_model(model_name)
    cols = m["cols"]
    sk   = m["sk"]

    log(f"[ml.churn] lendo {src} ...")
    df = pd.read_sql(f'SELECT * FROM "{FSCH}"."features_scoring"', engine)
    if df.empty:
        raise RuntimeError(f"Tabela '{src}' está vazia.")

    if "cliente_id" not in df.columns:
        raise RuntimeError("Coluna 'cliente_id' ausente em features_scoring.")

    X = df[cols].fillna(0.0).values
    proba = sk.predict_proba(X)[:, 1]

    out = pd.DataFrame({
        "cliente_id": df["cliente_id"],
        "proba_churn": proba,
        "risco": (proba * 100.0),
        "updated_at": _now_iso(),
    })

    log(f"[ml.churn] escrevendo {FSCH}.risk_scores ({len(out)}) ...")
    with engine.begin() as conn:
        out.to_sql("risk_scores", conn.connection, schema=FSCH, if_exists="replace", index=False)

    return {"rows": int(len(out))}

# ---------------------------- CLUSTERS ----------------------------

def train_cluster_model(
    log: Callable[[str], None],
    *,
    n_clusters: int = 4,
    model_name: str = "cluster_model.pkl",
    features_schema: str | None = None
) -> Dict[str, int | str]:
    FSCH = (features_schema or settings.FEATURES_SCHEMA or "public").strip()
    src = f"{FSCH}.features_cluster"
    if not _table_exists(src):
        raise RuntimeError(f"Tabela '{src}' não encontrada. Gere as features de cluster (treino).")

    log(f"[ml.cluster] lendo {src} ...")
    df = pd.read_sql(f'SELECT * FROM "{FSCH}"."features_cluster"', engine)
    if df.empty:
        raise RuntimeError(f"Tabela '{src}' está vazia.")
    if "cliente_id" not in df.columns:
        raise RuntimeError("Coluna 'cliente_id' ausente em features_cluster.")

    feat_cols = _numeric_feature_cols(df, drop=["cliente_id"])
    if not feat_cols:
        raise RuntimeError("Nenhuma coluna numérica de feature encontrada para clustering.")
    X = df[feat_cols].fillna(0.0).values

    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    from sklearn.cluster import KMeans

    pipe = make_pipeline(StandardScaler(), KMeans(n_clusters=int(n_clusters), n_init="auto", random_state=42))
    log(f"[ml.cluster] treinando KMeans(n_clusters={int(n_clusters)}) ...")
    labels = pipe.fit_predict(X)

    payload = {"sk": pipe, "cols": feat_cols, "schema": FSCH, "trained_at": _now_iso()}
    path = save_model(payload, model_name)

    out = pd.DataFrame({
        "cliente_id": df["cliente_id"],
        "cluster": labels,
        "updated_at": _now_iso(),
    })

    log(f"[ml.cluster] gravando {FSCH}.clusters_labels ({len(out)}) ...")
    with engine.begin() as conn:
        out.to_sql("clusters_labels", conn.connection, schema=FSCH, if_exists="replace", index=False)

    return {"model_path": path, "n_clusters": int(n_clusters), "rows": int(len(out))}


def predict_cluster_model(
    log: Callable[[str], None],
    *,
    model_name: str = "cluster_model.pkl",
    features_schema: str | None = None
) -> Dict[str, int]:
    FSCH = (features_schema or settings.FEATURES_SCHEMA or "public").strip()
    src = f"{FSCH}.features_cluster_scoring"
    if not _table_exists(src):
        raise RuntimeError(f"Tabela '{src}' não encontrada. Gere as features de cluster (scoring).")

    m = load_model(model_name)
    cols = m["cols"]
    sk   = m["sk"]

    log(f"[ml.cluster] lendo {src} ...")
    df = pd.read_sql(f'SELECT * FROM "{FSCH}"."features_cluster_scoring"', engine)
    if df.empty:
        raise RuntimeError(f"Tabela '{src}' está vazia.")
    if "cliente_id" not in df.columns:
        raise RuntimeError("Coluna 'cliente_id' ausente em features_cluster_scoring.")

    X = df[cols].fillna(0.0).values
    labels = sk.predict(X)

    out = pd.DataFrame({
        "cliente_id": df["cliente_id"],
        "cluster": labels,
        "updated_at": _now_iso(),
    })

    log(f"[ml.cluster] gravando {FSCH}.clusters_labels_scoring ({len(out)}) ...")
    with engine.begin() as conn:
        out.to_sql("clusters_labels_scoring", conn.connection, schema=FSCH, if_exists="replace", index=False)

    return {"rows": int(len(out))}


if __name__ == "__main__":
    print("ml.py: pronto. Use via /api/ops/execute.")
