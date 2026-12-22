"""Create the application schema and protect the history table from mutation."""

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app import models as _models  # noqa: F401 - register ORM models in Base.metadata
from app.database import Base, engine


def create_schema(target_engine: Engine = engine) -> None:
    Base.metadata.create_all(bind=target_engine)
    if target_engine.dialect.name == "postgresql":
        with target_engine.begin() as connection:
            connection.execute(text("""
                CREATE OR REPLACE FUNCTION prevent_credit_history_mutation()
                RETURNS trigger AS $$
                BEGIN
                    RAISE EXCEPTION 'credit_application_history is append-only';
                END;
                $$ LANGUAGE plpgsql;
            """))
            connection.execute(text("""
                DROP TRIGGER IF EXISTS trg_credit_application_history_immutable
                ON credit_application_history;
            """))
            connection.execute(text("""
                CREATE TRIGGER trg_credit_application_history_immutable
                BEFORE UPDATE OR DELETE ON credit_application_history
                FOR EACH ROW EXECUTE FUNCTION prevent_credit_history_mutation();
            """))


def main() -> None:
    create_schema()
    print("Database schema is ready.")


if __name__ == "__main__":
    main()
