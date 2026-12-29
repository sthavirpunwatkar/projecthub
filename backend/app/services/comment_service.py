from app.core.exceptions import (
    CommentNotFoundException,
    TaskNotFoundException,
)
from app.repositories.comment_repository import CommentRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.comment import CommentCreate, CommentUpdate
from app.services.notification_service import NotificationService
from app.services.project_service import ProjectService

# Project roles that may delete other people's comments and attachments
MODERATOR_ROLES = {"owner", "admin"}


class CommentService:

    def __init__(
        self,
        repository: CommentRepository,
        task_repository: TaskRepository,
        project_service: ProjectService,
        notification_service: NotificationService,
    ):
        self.repository = repository
        self.task_repository = task_repository
        self.project_service = project_service
        self.notification_service = notification_service

    def _check_task_access(
        self,
        project_id: int,
        task_id: int,
        user_id: int,
        write: bool = False,
    ):
        # Membership first, so non-members learn nothing about tasks
        membership = self.project_service.verify_project_membership(
            project_id,
            user_id,
        )

        if write and membership.role == "viewer":
            raise PermissionError("Viewers cannot modify task comments")

        # The task must belong to the project whose role we just checked
        task = self.task_repository.get_by_id(task_id, project_id)
        if task is None:
            raise TaskNotFoundException(task_id)

        return membership, task

    def _get_comment(self, comment_id: int, task_id: int):
        comment = self.repository.get_by_id(comment_id, task_id)

        if comment is None:
            raise CommentNotFoundException(comment_id)

        return comment

    def create_comment(
        self,
        project_id: int,
        task_id: int,
        user_id: int,
        comment_data: CommentCreate,
    ):
        _, task = self._check_task_access(
            project_id, task_id, user_id, write=True
        )

        comment = self.repository.create(
            content=comment_data.content,
            task_id=task_id,
            user_id=user_id,
        )
        self.notification_service.notify_task_commented(
            project_id=project_id,
            task_id=task.id,
            task_title=task.title,
            comment_id=comment.id,
            actor_id=user_id,
            task_owner_id=task.user_id,
            task_assignee_id=task.assigned_to,
        )
        self.repository.commit()

        return comment

    def get_comments(
        self,
        project_id: int,
        task_id: int,
        user_id: int,
        skip: int = 0,
        limit: int = 10,
    ):
        self._check_task_access(project_id, task_id, user_id)

        return self.repository.get_all(task_id, skip, limit)

    def update_comment(
        self,
        project_id: int,
        task_id: int,
        comment_id: int,
        user_id: int,
        comment_data: CommentUpdate,
    ):
        self._check_task_access(project_id, task_id, user_id, write=True)

        comment = self._get_comment(comment_id, task_id)

        # No moderator exception: nobody may rewrite another person's words
        if comment.user_id != user_id:
            raise PermissionError("You can only edit your own comments")

        return self.repository.update(comment, comment_data.content)

    def delete_comment(
        self,
        project_id: int,
        task_id: int,
        comment_id: int,
        user_id: int,
    ):
        membership, _ = self._check_task_access(
            project_id, task_id, user_id, write=True
        )

        comment = self._get_comment(comment_id, task_id)

        if (
            comment.user_id != user_id
            and membership.role not in MODERATOR_ROLES
        ):
            raise PermissionError("You can only delete your own comments")

        self.repository.delete(comment)
