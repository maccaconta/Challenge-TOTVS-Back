import typer
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import f1_score
from app.services.features import training_frame
from app.services.model_store import save_model

app = typer.Typer(help="Treino de modelos (scikit-learn)")

@app.command()
def rf(n_estimators: int = 300, test_size: float = 0.2, random_state: int = 42):
    df = training_frame()
    y = df["target"]
    X = df.drop(columns=["target"])
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=test_size, random_state=random_state)
    model = RandomForestClassifier(n_estimators=n_estimators, n_jobs=-1, random_state=random_state).fit(Xtr, ytr)
    f1 = f1_score(yte, model.predict(Xte))
    save_model(model, {"algo": "RandomForest", "f1": float(f1)})
    typer.echo(f"F1={f1:.4f}")

if __name__ == "__main__":
    app()
