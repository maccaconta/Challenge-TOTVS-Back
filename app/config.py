from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, AliasChoices

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    CORS_ORIGINS: List[str] | str = ["*"]

    DATABASE_URL: Optional[str] = None
    PG_HOST: Optional[str] = Field(default=None, validation_alias=AliasChoices("PG_HOST","pg_host"))
    PG_PORT: int = Field(default=5432, validation_alias=AliasChoices("PG_PORT","pg_port"))
    PG_DB:   Optional[str] = Field(default=None, validation_alias=AliasChoices("PG_DB","pg_db"))
    PG_USER: Optional[str] = Field(default=None, validation_alias=AliasChoices("PG_USER","pg_user"))
    PG_PASSWORD: Optional[str] = Field(default=None, validation_alias=AliasChoices("PG_PASSWORD","pg_password"))
    PG_SSLMODE: str = Field(default="require", validation_alias=AliasChoices("PG_SSLMODE","PGSSLMODE"))

    INGEST_WORKERS: int = 2

    # Dashboard (MVs)
    ANALYTICS_SCHEMA: str = Field(default="analytics", validation_alias=AliasChoices("ANALYTICS_SCHEMA","analytics_schema"))
    # Features/ML (tabelas)
    FEATURES_SCHEMA:  str = Field(default="public",    validation_alias=AliasChoices("FEATURES_SCHEMA","features_schema"))

    def model_post_init(self, _):
        if isinstance(self.CORS_ORIGINS, str):
            self.CORS_ORIGINS = [s.strip() for s in self.CORS_ORIGINS.split(",") if s.strip()]
        # saneamento rápido (evita espaços)
        for k in ("PG_HOST","PG_DB","PG_USER","PG_PASSWORD","PG_SSLMODE","ANALYTICS_SCHEMA","FEATURES_SCHEMA"):
            v = getattr(self, k, None)
            if isinstance(v, str):
                setattr(self, k, v.strip())

        if not self.DATABASE_URL and all([self.PG_HOST, self.PG_DB, self.PG_USER, self.PG_PASSWORD]):
            from sqlalchemy.engine import URL
            self.DATABASE_URL = str(URL.create(
                drivername="postgresql+psycopg2",
                username=self.PG_USER,
                password=self.PG_PASSWORD,
                host=self.PG_HOST,
                port=self.PG_PORT,
                database=self.PG_DB,
                query={"sslmode": self.PG_SSLMODE or "require"},
            ))
        if not self.DATABASE_URL:
            self.DATABASE_URL = "sqlite:///./local.db"

settings = Settings()
