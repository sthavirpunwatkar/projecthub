
import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.task import Task
from app.repositories.task_repository import TaskRepository
from app.services.task_service import TaskService
from app.schemas.task import TaskCreate, TaskUpdate


@pytest.fixture
def service():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    db = TestingSessionLocal()

    repository = TaskRepository(db)
    task_service = TaskService(repository)

    yield task_service

    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_create_task(service):
    task_data = TaskCreate(
        title="Build ProjectHub",
        priority="high",
        due_date="2026-12-25",
    )

    task = service.create_task(task_data)

    assert task.id is not None
    assert task.title == "Build ProjectHub"
    assert task.priority == "high"


def test_update_task(service):
    task_data = TaskCreate(
        title="Initial title",
        priority="low",
        due_date="2026-12-25",
    )

    task = service.create_task(task_data)

    update_data = TaskUpdate(title="Updated title")

    updated_task = service.update_task(task.id, update_data)

    assert updated_task.title == "Updated title"
    assert updated_task.priority == "low"


def test_update_nonexistent_task(service):
    update_data = TaskUpdate(title="Updated title")

    result = service.update_task(999, update_data)

    assert result is None
