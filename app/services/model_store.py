# app/services/model_store.py
from __future__ import annotations
import os, joblib
from ..config import settings

def _path(name: str) -> str:
    base = getattr(settings, "MODEL_DIR", "models")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, name)

def save_model(obj, name: str) -> str:
    p = _path(name)
    joblib.dump(obj, p)
    return p

def load_model(name: str):
    p = _path(name)
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    return joblib.load(p)
