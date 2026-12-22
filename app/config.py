import os

from pydantic import BaseModel


class Settings(BaseModel):
    database_url: str = os.getenv(
        "DATABASE_URL", "sqlite+pysqlite:///./consumer_credit_local.db"
    )
    app_title: str = "Consumer Credit Application API"
    app_version: str = "1.0.0"


settings = Settings()
