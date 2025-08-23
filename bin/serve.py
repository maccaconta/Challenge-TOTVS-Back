import os, typer
from app import create_app

cli = typer.Typer(help="Serviço Flask (API)")

@cli.command()
def dev(host: str="0.0.0.0", port: int=8000):
    app = create_app()
    app.run(host=host, port=port, debug=True)

@cli.command()
def prod(bind: str="0.0.0.0:8000", workers: int=2):
    os.execvp("gunicorn", ["gunicorn", "-w", str(workers), "-b", bind, "app:create_app()"])

if __name__ == "__main__":
    cli()
