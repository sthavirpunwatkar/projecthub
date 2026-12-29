
import pytest

from app.models.task import Task
from app.repositories.activity_log_repository import ActivityLogRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.task_repository import TaskRepository
from app.repositories.project_repository import ProjectRepository
from app.services.activity_log_service import ActivityLogService
from app.services.notification_service import NotificationService
from app.services.task_service import TaskService
from app.services.project_service import ProjectService
from app.schemas.task import TaskCreate, TaskUpdate
from app.models.user import User
from datetime import date,timedelta



@pytest.fixture
def service(db_session):
    db = db_session

    user = User(
        username="service_user",
        email="service@example.com",
        hashed_password="fake-hash",
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    # Create the project repository
    project_repository = ProjectRepository(db)

    # Create a project (the user becomes its owner)
    project = project_repository.create(
        project_data={"name": "Service Test Project"},
        user_id=user.id,
    )

    # Create both services using the same database session
    activity_log_service = ActivityLogService(ActivityLogRepository(db))
    notification_service = NotificationService(NotificationRepository(db))
    project_service = ProjectService(
        project_repository, activity_log_service, notification_service
    )

    task_service = TaskService(
        TaskRepository(db),
        project_service,
        activity_log_service,
        notification_service,
    )

    yield task_service, user.id, project.id


def test_create_task(service):
    task_service, user_id, project_id = service

    task_data = TaskCreate(
        title="Build ProjectHub",
        priority="high",
        due_date=date.today() + timedelta(days=7),
    )

    task = task_service.create_task(task_data, user_id, project_id)

    assert task.title == "Build ProjectHub"
    assert task.priority == "high"
    assert task.user_id == user_id
    assert task.project_id ==project_id


def test_update_task(service):
    task_service, user_id , project_id = service

    task_data = TaskCreate(
        title="Initial title",
        priority="low",
        due_date=date.today() + timedelta(days=7),
    )

    task = task_service.create_task(task_data, user_id, project_id)

    update_data = TaskUpdate(title="Updated title")

    updated_task = task_service.update_task(
        task.id,
        project_id,
        user_id,
        update_data,
    )

    assert updated_task.title == "Updated title"
    assert updated_task.priority == "low"


def test_update_nonexistent_task(service):
    task_service, user_id , project_id = service

    update_data = TaskUpdate(title="Updated title")

    result = task_service.update_task(
        999,
        project_id,
        user_id,
        update_data,
    )

    assert result is None