# app/services/ml.py
import os, time, json
import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, log_loss, accuracy_score, average_precision_score
from sqlalchemy import text
from .dbtools import query_df
from sqlalchemy import text

from ..config import settings


MODEL_DIR = os.getenv("MODEL_DIR", "./models")
os.makedirs(MODEL_DIR, exist_ok=True)

def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")

def _log(msg):
    print(f"[ml] {_now()} {msg}", flush=True)

def train_churn(engine, features_schema=None, table="features_churn",
                model_name="churn_logit", test_size=0.2, penalty="l2", C=1.0, max_iter=500):
    FSCH = features_schema or settings.FEATURES_SCHEMA or "analytics"

    _log(f"train_churn: schema={FSCH} table={table}")
    df = query_df(engine, f'SELECT * FROM "{FSCH}"."{table}"')
    if df.empty:
        raise RuntimeError(f"features vazia: {FSCH}.{table}")

    # ==== montar X,y (exemplo: rótulo sintético; ajuste p/ o seu critério) ====
    # Aqui usamos um proxy: churn=1 se nps_min<=6 OU uso_delta_30_60<0 OU tickets_90d alto.
    df["label"] = (
        ((df["nps_min"].fillna(0) <= 6) |
         (df["uso_delta_30_60"].fillna(0) < 0) |
         (df["tickets_90d"].fillna(0) >= df["tickets_90d"].fillna(0).median()))
    ).astype(int)

    features = [
        "mrr","uso_30d","uso_60d","uso_90d","uso_delta_30_60",
        "tickets_30d","tickets_60d","tickets_90d",
        "nps_avg","nps_min","nps_ult","tempo_contrato_meses","fat_faixa_num"
    ]
    X = df[features].fillna(0).to_numpy(dtype=float)
    y = df["label"].to_numpy(dtype=int)

    _log(f"features_churn: {df.shape[0]} linhas, {len(features)} features")
    _log(f"label balance: churn={int(y.sum())} | nao={int((y==0).sum())}")

    # split simples holdout
    n = len(y)
    n_test = max(1, int(n * test_size))
    idx = np.arange(n)
    np.random.default_rng(42).shuffle(idx)
    test_idx, train_idx = idx[:n_test], idx[n_test:]

    Xtr, ytr = X[train_idx], y[train_idx]
    Xte, yte = X[test_idx], y[test_idx]

    # treino
    clf = LogisticRegression(penalty=penalty, C=C, max_iter=max_iter, solver="lbfgs")


    classes, counts = np.unique(y, return_counts=True)
    print(f"[train_churn] y após join features×labels: {dict(zip(classes.tolist(), counts.tolist()))}", flush=True)
    if len(classes) < 2:
        raise RuntimeError("labels com 1 classe após join — recarregue analytics.labels_churn (veja script SQL).")

    clf.fit(Xtr, ytr)
    proba = clf.predict_proba(Xte)[:,1]
    yhat  = (proba >= 0.5).astype(int)

    # métricas
    metrics = {
        "auc": float(roc_auc_score(yte, proba)),
        "logloss": float(log_loss(yte, proba, labels=[0,1])),
        "acc": float(accuracy_score(yte, yhat)),
        "pr_auc": float(average_precision_score(yte, proba)),
        "n_train": int(len(ytr)),
        "n_test": int(len(yte)),
        "test_size": float(test_size),
    }
    _log(f"metrics: {json.dumps(metrics)}")

    # salvar modelo (joblib)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    path_ver = os.path.join(MODEL_DIR, f"{model_name}_{stamp}.joblib")
    path_link = os.path.join(MODEL_DIR, f"{model_name}.joblib")
    joblib.dump({"model": clf, "features": features, "metrics": metrics}, path_ver)
    joblib.dump({"model": clf, "features": features, "metrics": metrics}, path_link)  # atalho
    _log(f"saved: {path_ver} e {path_link}")

    # (opcional) registrar no DB
    with engine.begin() as conn:
        conn.execute(text("""
                          INSERT INTO analytics.model_churn_registry(model_name, version, created_at, meta_json)
                          VALUES (:name, (SELECT COALESCE(MAX(version), 0) + 1
                                          FROM analytics.model_churn_registry
                                          WHERE model_name = :name),
                                  now(), :meta)
                          """), {"name": model_name, "meta": json.dumps(metrics)})

    return {"status": "ok", "metrics": metrics, "model_file": path_link}

def predict_churn(engine, model_name="churn_logit", features_schema=None, table="features_churn"):
    FSCH = features_schema or settings.FEATURES_SCHEMA or "analytics"

    _log(f"predict_churn: schema={FSCH} table={table}")
    bundle = joblib.load(os.path.join(MODEL_DIR, f"{model_name}.joblib"))
    clf = bundle["model"]
    features = bundle["features"]

    df = query_df(engine, f'SELECT cd_cliente, {",".join(features)} FROM "{FSCH}"."{table}"')
    if df.empty:
        raise RuntimeError(f"features vazia: {FSCH}.{table}")

    X = df[features].fillna(0).to_numpy(float)
    proba = clf.predict_proba(X)[:,1]
    df_out = pd.DataFrame({
        "cd_cliente": df["cd_cliente"].astype(str).str[:8],
        "risk_score": np.round(proba*100, 2),
        "risk_cluster": np.select(
            [proba>=0.80, proba>=0.50], ["Alto","Médio"], default="Baixo"
        ),
    })

    # upsert no risk_scores`
    _log(f"upsert risk_scores: {len(df_out)} linhas")
    with engine.begin() as conn:
      for chunk in np.array_split(df_out, max(1, len(df_out)//5000)):
          rows = chunk.to_dict(orient="records")
          conn.execute(text("""
            INSERT INTO analytics.risk_scores(cd_cliente, risk_score, risk_cluster, updated_at)
            SELECT x.cd_cliente, x.risk_score, x.risk_cluster, now()
            FROM jsonb_to_recordset(:rows::jsonb) AS x(cd_cliente varchar(8), risk_score numeric, risk_cluster text)
            ON CONFLICT (cd_cliente) DO UPDATE
              SET risk_score   = EXCLUDED.risk_score,
                  risk_cluster = EXCLUDED.risk_cluster,
                  updated_at   = now()
          """), {"rows": json.dumps(rows)})

    return {"status": "ok", "upserts": int(len(df_out))}
