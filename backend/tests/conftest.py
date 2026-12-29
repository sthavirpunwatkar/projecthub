import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://projecthub:projecthub_dev@localhost:5432/projecthub_test",
)

# The tests erase this database, so never accept any other kind of name
_url = make_url(TEST_DATABASE_URL)
if not (_url.database or "").endswith("_test"):
    raise RuntimeError("TEST_DATABASE_URL must name a database ending in _test")

# Must happen before the app (or Alembic) is imported
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.main import app
from app.api.dependencies import get_db
from app.core.database import SessionLocal, engine
from app.core.security import create_access_token
from app.core import rate_limit


def _create_database_if_missing():
    admin = create_engine(
        _url.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )

    try:
        with admin.connect() as connection:
            exists = connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": _url.database},
            )
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{_url.database}"'))
    finally:
        admin.dispose()


def _empty_schema():
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))


def _alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return config


@pytest.fixture(scope="session")
def migrated_database():
    """Build the schema once, using the real migrations."""
    _create_database_if_missing()
    _empty_schema()
    command.upgrade(_alembic_config(), "head")


@pytest.fixture
def empty_database(migrated_database):
    """For migration tests: start with nothing, then restore the schema."""
    _empty_schema()

    try:
        yield _alembic_config()
    finally:
        _empty_schema()
        command.upgrade(_alembic_config(), "head")


@pytest.fixture(autouse=True)
def reset_rate_limit():
    # Login limits are global, so don't let them leak between tests
    rate_limit.clear()
    yield
    rate_limit.clear()


@pytest.fixture
def db_session(migrated_database):
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
        with engine.begin() as connection:
            connection.execute(
                text(
                    "TRUNCATE attachments, notifications, tasks, project_members, projects, users "
                    "RESTART IDENTITY CASCADE"
                )
            )


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def authenticated_client(client):
    response = client.post(
        "/api/v1/users/register",
        json={
            "username": "task_test_user",
            "email": "task_test@example.com",
            "password": "TestPassword@123",
        },
    )

    assert response.status_code == 201

    user_id = response.json()["id"]

    token = create_access_token(
        data={"sub": str(user_id)}
    )

    client.headers.update({
        "Authorization": f"Bearer {token}"
    })

    return client


@pytest.fixture
def user_factory(client):
    def create_user(username: str):
        response = client.post(
            "/api/v1/users/register",
            json={
                "username": username,
                "email": f"{username}@example.com",
                "password": "TestPassword@123",
            },
        )

        assert response.status_code == 201

        user_id = response.json()["id"]

        token = create_access_token(
            data={"sub": str(user_id)}
        )

        return {
            "id": user_id,
            "headers": {
                "Authorization": f"Bearer {token}"
            },
        }

    return create_user
