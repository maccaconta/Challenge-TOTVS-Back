from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from .config import settings

url = make_url(settings.DATABASE_URL)
q = dict(url.query) if url.query is not None else {}
q["sslmode"] = getattr(settings, "PG_SSLMODE", "require") or "require"
url = url.set(query=q)

# DEBUG: mostre o host/porta/db/sslmode e um hash do usuário/senha (sem vazar)
def _safe_dbg(u):
    masked = u._replace(password="***")
    info = {
        "driver": masked.drivername,
        "host":   masked.host,
        "port":   masked.port,
        "db":     masked.database,
        "user":   masked.username,
        "sslmode": masked.query.get("sslmode"),
        "has_pwd": bool(u.password),
        "pwd_len": len(u.password or ""),
    }
    print("[DB] Effective URL:", info, flush=True)

_safe_dbg(url)

engine = create_engine(url, pool_pre_ping=True, future=True)
