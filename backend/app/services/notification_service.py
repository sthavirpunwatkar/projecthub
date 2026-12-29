from datetime import datetime, timezone

from app.models.notification import Notification
from app.repositories.notification_repository import NotificationRepository
from app.schemas.notification import NotificationResourceType, NotificationType


class NotificationService:

    def __init__(self, repository: NotificationRepository):
        self.repository = repository

    def _emit(
        self,
        *,
        recipient_ids: set[int],
        actor_id: int,
        project_id: int,
        resource_type: NotificationResourceType,
        resource_id: int,
        notification_type: NotificationType,
        title: str,
        message: str,
        require_membership: bool = False,
    ) -> None:
        """Add notifications to the current transaction. Caller commits."""
        targets = {uid for uid in recipient_ids if uid != actor_id}
        if require_membership:
            targets = self.repository.filter_member_ids(project_id, targets)
        if not targets:
            return
        self.repository.add_many(
            [
                Notification(
                    recipient_id=recipient_id,
                    actor_id=actor_id,
                    project_id=project_id,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    notification_type=notification_type,
                    title=title,
                    message=message,
                )
                for recipient_id in targets
            ]
        )

    def notify_task_assignment_changed(
        self,
        *,
        project_id: int,
        task_id: int,
        task_title: str,
        actor_id: int,
        previous_assignee_id: int | None,
        new_assignee_id: int | None,
    ) -> None:
        if previous_assignee_id == new_assignee_id:
            return
        if previous_assignee_id is not None:
            self._emit(
                recipient_ids={previous_assignee_id},
                actor_id=actor_id,
                project_id=project_id,
                resource_type="task",
                resource_id=task_id,
                notification_type="task_unassigned",
                title="Task unassigned",
                message=f"You were unassigned from task '{task_title}'.",
                require_membership=True,
            )
        if new_assignee_id is not None:
            self._emit(
                recipient_ids={new_assignee_id},
                actor_id=actor_id,
                project_id=project_id,
                resource_type="task",
                resource_id=task_id,
                notification_type="task_assigned",
                title="Task assigned",
                message=f"You were assigned to task '{task_title}'.",
            )

    def notify_task_status_changed(
        self,
        *,
        project_id: int,
        task_id: int,
        task_title: str,
        actor_id: int,
        task_owner_id: int,
        task_assignee_id: int | None,
        old_status: str,
        new_status: str,
    ) -> None:
        if old_status == new_status:
            return
        recipients = {task_owner_id}
        if task_assignee_id is not None:
            recipients.add(task_assignee_id)
        self._emit(
            recipient_ids=recipients,
            actor_id=actor_id,
            project_id=project_id,
            resource_type="task",
            resource_id=task_id,
            notification_type="task_status_changed",
            title="Task status changed",
            message=(
                f"Task '{task_title}' moved from "
                f"'{old_status}' to '{new_status}'."
            ),
            require_membership=True,
        )

    def notify_task_commented(
        self,
        *,
        project_id: int,
        task_id: int,
        task_title: str,
        comment_id: int,
        actor_id: int,
        task_owner_id: int,
        task_assignee_id: int | None,
    ) -> None:
        recipients = {task_owner_id}
        if task_assignee_id is not None:
            recipients.add(task_assignee_id)
        self._emit(
            recipient_ids=recipients,
            actor_id=actor_id,
            project_id=project_id,
            resource_type="comment",
            resource_id=comment_id,
            notification_type="comment_added",
            title="New comment",
            message=f"New comment on task '{task_title}'.",
            require_membership=True,
        )

    def notify_member_added(
        self,
        *,
        project_id: int,
        project_name: str,
        membership_id: int,
        actor_id: int,
        member_user_id: int,
        role: str,
    ) -> None:
        self._emit(
            recipient_ids={member_user_id},
            actor_id=actor_id,
            project_id=project_id,
            resource_type="project_member",
            resource_id=membership_id,
            notification_type="member_added",
            title="Added to project",
            message=f"You were added to project '{project_name}' as {role}.",
        )

    def notify_member_role_changed(
        self,
        *,
        project_id: int,
        project_name: str,
        membership_id: int,
        actor_id: int,
        member_user_id: int,
        old_role: str,
        new_role: str,
    ) -> None:
        if old_role == new_role:
            return
        self._emit(
            recipient_ids={member_user_id},
            actor_id=actor_id,
            project_id=project_id,
            resource_type="project_member",
            resource_id=membership_id,
            notification_type="member_role_changed",
            title="Project role updated",
            message=(
                f"Your role in project '{project_name}' changed "
                f"from {old_role} to {new_role}."
            ),
        )

    def notify_member_removed(
        self,
        *,
        project_id: int,
        project_name: str,
        membership_id: int,
        actor_id: int,
        member_user_id: int,
    ) -> None:
        self._emit(
            recipient_ids={member_user_id},
            actor_id=actor_id,
            project_id=project_id,
            resource_type="project_member",
            resource_id=membership_id,
            notification_type="member_removed",
            title="Removed from project",
            message=f"You were removed from project '{project_name}'.",
        )

    def list_notifications(
        self,
        recipient_id: int,
        *,
        unread_only: bool = False,
        skip: int = 0,
        limit: int = 10,
    ) -> list[Notification]:
        return self.repository.get_for_recipient(
            recipient_id,
            unread_only=unread_only,
            skip=skip,
            limit=limit,
        )

    def get_notification(
        self,
        notification_id: int,
        recipient_id: int,
    ) -> Notification | None:
        return self.repository.get_by_id_for_recipient(
            notification_id,
            recipient_id,
        )

    def count_unread(self, recipient_id: int) -> int:
        return self.repository.count_unread(recipient_id)

    def mark_as_read(
        self,
        notification_id: int,
        recipient_id: int,
    ) -> Notification | None:
        return self.repository.mark_read(
            notification_id,
            recipient_id,
            datetime.now(timezone.utc),
        )

    def mark_all_as_read(self, recipient_id: int) -> int:
        return self.repository.mark_all_read(
            recipient_id,
            datetime.now(timezone.utc),
        )

    def delete_notification(
        self,
        notification_id: int,
        recipient_id: int,
    ) -> bool:
        return self.repository.delete_by_id(notification_id, recipient_id)
