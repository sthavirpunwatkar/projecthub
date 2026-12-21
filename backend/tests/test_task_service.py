
import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.task import Task
from app.repositories.task_repository import TaskRepository
from app.services.task_service import TaskService
from app.schemas.task import TaskCreate, TaskUpdate
from app.models.user import User



@pytest.fixture
def service():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    user = User(
        username="service_user",
        email="service@example.com",
        hashed_password="fake-hash",
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    task_service = TaskService(TaskRepository(db))

    yield task_service, user.id

    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()

def test_create_task(service):
    task_service, user_id = service

    task_data = TaskCreate(
        title="Build ProjectHub",
        priority="high",
        due_date="2026-12-25",
    )

    task = task_service.create_task(task_data, user_id)

    assert task.title == "Build ProjectHub"
    assert task.priority == "high"
    assert task.user_id == user_id


def test_update_task(service):
    task_service, user_id = service

    task_data = TaskCreate(
        title="Initial title",
        priority="low",
        due_date="2026-12-25",
    )

    task = task_service.create_task(task_data, user_id)

    update_data = TaskUpdate(title="Updated title")

    updated_task = task_service.update_task(
        task.id,
        user_id,
        update_data,
    )

    assert updated_task.title == "Updated title"


def test_update_nonexistent_task(service):
    task_service, user_id = service

    update_data = TaskUpdate(title="Updated title")

    result = task_service.update_task(
        999,
        user_id,
        update_data,
    )

    assert result is None