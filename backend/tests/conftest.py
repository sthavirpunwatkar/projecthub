
import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.api.dependencies import get_db
from app.core.database import Base
from app.models.task import Task
from app.core.security import create_access_token

from app.models.project import Project
from app.models.project_member import ProjectMember


TEST_DATABASE_URL = "sqlite://"

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    autocommit=False,
)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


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