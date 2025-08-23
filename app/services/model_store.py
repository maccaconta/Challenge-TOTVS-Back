# backend/app/services/model_store.py
from pathlib import Path
import joblib
from ..config import settings

def model_path(name: str) -> Path:
    Path(settings.MODEL_DIR).mkdir(parents=True, exist_ok=True)
    return Path(settings.MODEL_DIR) / f"{name}.joblib"

def save_model(model, name: str):
    p = model_path(name)
    joblib.dump(model, p)
    return str(p)

def load_model(name: str):
    p = model_path(name)
    return joblib.load(p)
