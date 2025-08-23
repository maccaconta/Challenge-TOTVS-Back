from flask import Blueprint, request, jsonify
import pandas as pd
from ..services.model_store import load_model

bp = Blueprint("predict", __name__)

@bp.post("/predict")
def predict():
    payload = request.get_json(force=True)
    bundle = load_model()
    if not bundle:
        return jsonify({"error": "model_not_trained"}), 400
    model = bundle["model"]
    X = pd.DataFrame([payload["features"]])
    yhat = model.predict(X)[0]
    proba = getattr(model, "predict_proba", None)
    p = float(proba(X)[0,1]) if proba else None
    return jsonify({"prediction": int(yhat), "proba": p, "meta": bundle.get("meta", {})})
