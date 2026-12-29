
from collections.abc import Generator

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import (
    MAX_FILES_PER_UPLOAD,
    MAX_UPLOAD_SIZE_BYTES,
    UPLOAD_DIR,
)
from app.core.database import SessionLocal
from app.core.storage import FileStorage, LocalFileStorage
from app.repositories.attachment_repository import AttachmentRepository
from app.repositories.task_repository import TaskRepository
from app.services.attachment_service import AttachmentService
from app.services.task_service import TaskService
from fastapi.security import OAuth2PasswordBearer

from app.core.security import decode_access_token
from app.repositories.user_repository import UserRepository
from app.models.user import User

from app.repositories.activity_log_repository import ActivityLogRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.comment_repository import CommentRepository
from app.services.activity_log_service import ActivityLogService
from app.services.notification_service import NotificationService
from app.services.project_service import ProjectService
from app.services.comment_service import CommentService

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/users/login"
)

def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_activity_log_service(
    db: Session = Depends(get_db),
) -> ActivityLogService:
    return ActivityLogService(ActivityLogRepository(db))


def get_notification_service(
    db: Session = Depends(get_db),
) -> NotificationService:
    return NotificationService(NotificationRepository(db))


def get_file_storage() -> FileStorage:
    return LocalFileStorage(UPLOAD_DIR)


def get_attachment_service(
    db: Session = Depends(get_db),
    storage: FileStorage = Depends(get_file_storage),
) -> AttachmentService:
    attachment_repository = AttachmentRepository(db)
    task_repository = TaskRepository(db)
    project_repository = ProjectRepository(db)
    activity_log_service = ActivityLogService(ActivityLogRepository(db))
    notification_service = NotificationService(NotificationRepository(db))
    project_service = ProjectService(
        project_repository, activity_log_service, notification_service
    )
    return AttachmentService(
        repository=attachment_repository,
        task_repository=task_repository,
        project_service=project_service,
        storage=storage,
        max_file_size=MAX_UPLOAD_SIZE_BYTES,
        max_files=MAX_FILES_PER_UPLOAD,
    )


def get_task_service(
    db: Session = Depends(get_db),
) -> TaskService:
    task_repository = TaskRepository(db)
    project_repository = ProjectRepository(db)
    activity_log_service = ActivityLogService(ActivityLogRepository(db))
    notification_service = NotificationService(NotificationRepository(db))

    project_service = ProjectService(
        project_repository, activity_log_service, notification_service
    )

    return TaskService(
        task_repository,
        project_service,
        activity_log_service,
        notification_service,
    )

def get_project_service(
    db: Session = Depends(get_db),
) -> ProjectService:
    repository = ProjectRepository(db)
    activity_log_service = ActivityLogService(ActivityLogRepository(db))
    notification_service = NotificationService(NotificationRepository(db))
    return ProjectService(
        repository, activity_log_service, notification_service
    )


def get_comment_service(
    db: Session = Depends(get_db),
) -> CommentService:
    comment_repository = CommentRepository(db)
    task_repository = TaskRepository(db)
    project_repository = ProjectRepository(db)
    activity_log_service = ActivityLogService(ActivityLogRepository(db))
    notification_service = NotificationService(NotificationRepository(db))
    project_service = ProjectService(
        project_repository, activity_log_service, notification_service
    )
    return CommentService(
        comment_repository,
        task_repository,
        project_service,
        notification_service,
    )


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:

    payload = decode_access_token(token)

    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    repository = UserRepository(db)
    user = repository.get_by_id(int(user_id))

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


