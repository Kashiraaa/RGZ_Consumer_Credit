import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401 - register ORM models
from app.database import Base, get_db
from app.main import app
from scripts.create_schema import create_schema


@pytest.fixture()
def client():
    test_database_url = os.getenv("TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:")
    kwargs = {"pool_pre_ping": True}
    if test_database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in test_database_url:
            kwargs["poolclass"] = StaticPool
    test_engine = create_engine(test_database_url, **kwargs)
    Base.metadata.drop_all(test_engine)
    create_schema(test_engine)
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(test_engine)
    test_engine.dispose()
