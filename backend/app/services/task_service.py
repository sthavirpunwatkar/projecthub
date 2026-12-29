from app.core.exceptions import InvalidStatusTransition
from app.repositories.task_repository import TaskRepository
from app.services.activity_log_service import ActivityLogService
from app.services.notification_service import NotificationService
from app.services.project_service import ProjectService
from app.schemas.task import TaskCreate, TaskStatus, TaskUpdate

# Current status -> statuses it may move to
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "todo": {"in_progress"},
    "in_progress": {"todo", "in_review"},
    "in_review": {"in_progress", "completed"},
    "completed": {"in_progress"},
}

TASK_SNAPSHOT_FIELDS = (
    "title",
    "description",
    "priority",
    "status",
    "start_date",
    "due_date",
    "assigned_to",
)


def _task_snapshot(task) -> dict:
    return {field: getattr(task, field) for field in TASK_SNAPSHOT_FIELDS}


def _task_diff(existing_task, new_values: dict) -> tuple[dict, dict]:
    before = {}
    after = {}
    for key, new_value in new_values.items():
        old_value = getattr(existing_task, key)
        if old_value != new_value:
            before[key] = old_value
            after[key] = new_value
    return before, after


class TaskService:

    def __init__(
        self,
        repository: TaskRepository,
        project_service: ProjectService,
        activity_log_service: ActivityLogService,
        notification_service: NotificationService,
    ):
        self.repository = repository
        self.project_service = project_service
        self.activity_log_service = activity_log_service
        self.notification_service = notification_service

    def _check_project_access(
        self,
        project_id: int,
        user_id: int,
        write: bool = False,
    ):
        membership = self.project_service.verify_project_membership(
            project_id,
            user_id,
        )

        if write and membership.role == "viewer":
            raise PermissionError("Viewers cannot modify project tasks")

        return membership

    def create_task(
    self,
    task_data: TaskCreate,
    user_id: int,
    project_id: int,
    ):
        self._check_project_access(
            project_id,
            user_id,
            write=True,
        )

        task = self.repository.create(
            task_data.model_dump(),
            user_id=user_id,
            project_id=project_id,
        )
        self.activity_log_service.record(
            actor_id=user_id,
            project_id=project_id,
            resource_type="task",
            resource_id=task.id,
            action="task_created",
            after=_task_snapshot(task),
        )
        self.repository.commit()

        return task
    
    def get_task(
        self,
        task_id: int,
        project_id: int,
        user_id: int,
    ):
        self._check_project_access(project_id, user_id)

        return self.repository.get_by_id(task_id, project_id)

    def get_all_tasks(
    self,
    project_id: int,
    user_id: int,
    skip=0,
    limit=10,
    priority=None,
    sort_by="created_at",
    order="desc",
    status=None,
    ):
        self._check_project_access(project_id, user_id)

        return self.repository.get_all(
            project_id=project_id,
            skip=skip,
            limit=limit,
            priority=priority,
            sort_by=sort_by,
            order=order,
            status=status,
        )

    def update_task(
    self,
    task_id: int,
    project_id: int,
    user_id: int,
    task_data: TaskUpdate,
    ):
        self._check_project_access(
            project_id,
            user_id,
            write=True,
        )

        existing_task = self.repository.get_by_id(task_id, project_id)

        if existing_task is None:
            return None

        update_data = task_data.model_dump(exclude_unset=True)

        current_data = {
            "title": existing_task.title,
            "description": existing_task.description,
            "priority": existing_task.priority,
            "start_date": existing_task.start_date,
            "due_date": existing_task.due_date,
        }

        merged_data = {**current_data, **update_data}
        validated_task = TaskCreate.model_validate(merged_data)
        new_values = validated_task.model_dump()
        before, after = _task_diff(existing_task, new_values)

        if not before:
            return existing_task

        task = self.repository.update(
            task_id,
            project_id,
            new_values,
        )
        self.activity_log_service.record(
            actor_id=user_id,
            project_id=project_id,
            resource_type="task",
            resource_id=task.id,
            action="task_updated",
            before=before,
            after=after,
        )
        self.repository.commit()

        return task

    def replace_task(
    self,
    task_id: int,
    project_id: int,
    user_id: int,
    task_data: TaskCreate,
    ):
        self._check_project_access(
            project_id,
            user_id,
            write=True,
        )

        existing_task = self.repository.get_by_id(task_id, project_id)

        if existing_task is None:
            return None

        new_values = task_data.model_dump()
        before, after = _task_diff(existing_task, new_values)

        if not before:
            return existing_task

        task = self.repository.replace(
            task_id,
            project_id,
            new_values,
        )
        self.activity_log_service.record(
            actor_id=user_id,
            project_id=project_id,
            resource_type="task",
            resource_id=task.id,
            action="task_updated",
            before=before,
            after=after,
        )
        self.repository.commit()

        return task

    def get_assigned_tasks(self, user_id: int, skip: int = 0, limit: int = 10):
        # No single project to check: the query filters by membership
        return self.repository.get_assigned_to(user_id, skip, limit)

    def assign_task(
        self,
        task_id: int,
        project_id: int,
        user_id: int,
        assignee_id: int | None,
    ):
        self._check_project_access(project_id, user_id, write=True)

        if self.repository.get_by_id(task_id, project_id) is None:
            return None

        # One message for every reason, so user IDs can't be probed
        if assignee_id is not None and not self.project_service.can_be_assigned(
            project_id, assignee_id
        ):
            raise ValueError("User cannot be assigned to tasks in this project")

        task = self.repository.get_by_id(task_id, project_id, for_update=True)

        if task is None:
            return None

        old_assignee = task.assigned_to
        if old_assignee == assignee_id:
            return task

        task = self.repository.set_assignee(task, assignee_id)
        self.activity_log_service.record(
            actor_id=user_id,
            project_id=project_id,
            resource_type="task",
            resource_id=task.id,
            action="task_assigned",
            before={"assigned_to": old_assignee},
            after={"assigned_to": assignee_id},
        )
        self.notification_service.notify_task_assignment_changed(
            project_id=project_id,
            task_id=task.id,
            task_title=task.title,
            actor_id=user_id,
            previous_assignee_id=old_assignee,
            new_assignee_id=assignee_id,
        )
        self.repository.commit()

        return task

    def change_status(
        self,
        task_id: int,
        project_id: int,
        user_id: int,
        new_status: TaskStatus,
    ):
        self._check_project_access(project_id, user_id, write=True)

        task = self.repository.get_by_id(
            task_id, project_id, for_update=True
        )

        if task is None:
            return None

        # Repeating a request is harmless
        if task.status == new_status:
            return task

        if new_status not in ALLOWED_TRANSITIONS[task.status]:
            raise InvalidStatusTransition(task.status, new_status)

        old_status = task.status
        task = self.repository.set_status(task, new_status)
        self.activity_log_service.record(
            actor_id=user_id,
            project_id=project_id,
            resource_type="task",
            resource_id=task.id,
            action="task_status_changed",
            before={"status": old_status},
            after={"status": new_status},
        )
        self.notification_service.notify_task_status_changed(
            project_id=project_id,
            task_id=task.id,
            task_title=task.title,
            actor_id=user_id,
            task_owner_id=task.user_id,
            task_assignee_id=task.assigned_to,
            old_status=old_status,
            new_status=new_status,
        )
        self.repository.commit()

        return task

    def delete_task(
    self,
    task_id: int,
    project_id: int,
    user_id: int,
    ):
        self._check_project_access(
            project_id,
            user_id,
            write=True,
        )

        existing_task = self.repository.get_by_id(task_id, project_id)

        if existing_task is None:
            return False

        before = _task_snapshot(existing_task)
        deleted = self.repository.delete(task_id, project_id)

        if deleted:
            self.activity_log_service.record(
                actor_id=user_id,
                project_id=project_id,
                resource_type="task",
                resource_id=task_id,
                action="task_deleted",
                before=before,
            )
            self.repository.commit()

        return deleted
