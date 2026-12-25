from app.repositories.task_repository import TaskRepository
from app.services.project_service import ProjectService
from app.schemas.task import TaskCreate, TaskUpdate


class TaskService:

    def __init__(
        self,
        repository: TaskRepository,
        project_service: ProjectService,
    ):
        self.repository = repository
        self.project_service = project_service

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

        return self.repository.create(
            task_data.model_dump(),
            user_id=user_id,
            project_id=project_id,
        )
    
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
    ):
        self._check_project_access(project_id, user_id)

        return self.repository.get_all(
            project_id=project_id,
            skip=skip,
            limit=limit,
            priority=priority,
            sort_by=sort_by,
            order=order,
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

        return self.repository.update(
            task_id,
            project_id,
            validated_task.model_dump(),
        )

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

        return self.repository.replace(
            task_id,
            project_id,
            task_data.model_dump(),
        )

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

        return self.repository.delete(task_id, project_id)
