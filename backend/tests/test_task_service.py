
from app.repositories.task_repository import TaskRepository
from app.services.task_service import TaskService
from app.schemas.task import TaskCreate, TaskUpdate


def test_create_task():
    repository = TaskRepository()
    service = TaskService(repository)

    task_data = TaskCreate(
        title="Build ProjectHub API",
        priority="medium",
        start_date="2026-12-10",
        due_date="2026-12-20",
    )

    task = service.create_task(task_data)

    assert task["id"] == 1
    assert task["title"] == "Build ProjectHub API"


def test_update_task():
    repository = TaskRepository()
    service = TaskService(repository)

    task = service.create_task(
        TaskCreate(
            title="Build ProjectHub API",
            priority="medium",
            start_date="2026-12-10",
            due_date="2026-12-20",
        )
    )

    updated_task = service.update_task(
        task["id"],
        TaskUpdate(priority="high"),
    )

    assert updated_task["priority"] == "high"
    assert updated_task["title"] == "Build ProjectHub API"


def test_update_nonexistent_task():
    repository = TaskRepository()
    service = TaskService(repository)

    result = service.update_task(
        999,
        TaskUpdate(priority="high"),
    )

    assert result is None
