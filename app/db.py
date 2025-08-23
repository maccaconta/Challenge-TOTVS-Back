# app/db.py
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from .config import settings

url = make_url(settings.DATABASE_URL)

# injeta/garante sslmode=require (ou o que vier no .env)
q = dict(url.query) if url.query is not None else {}
q["sslmode"] = getattr(settings, "PG_SSLMODE", "require") or "require"

# Se precisar validar certificado (verify-full), descomente e aponte para o bundle da AWS
# q["sslrootcert"] = "/absolute/path/rds-combined-ca-bundle.pem"

url = url.set(query=q)

# DEBUG opcional (não imprime senha)
# print("DB URL efetivo:", url._replace(password="***"))

engine = create_engine(url, pool_pre_ping=True, future=True)
