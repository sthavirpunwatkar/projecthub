
from app.repositories.task_repository import TaskRepository
from app.schemas.task import TaskCreate, TaskUpdate, TaskReplace


class TaskService:

    def __init__(self, repository: TaskRepository):
        self.repository = repository

    def create_task(self, task_data: TaskCreate):
        data = task_data.model_dump()

        return self.repository.create(data)

    def get_task(self, task_id: int):
        return self.repository.get_by_id(task_id)

    def update_task(
        self,
        task_id: int,
        task_data: TaskUpdate,
    ):
        existing_task = self.repository.get_by_id(task_id)

        if existing_task is None:
            return None

        # Extract only the fields belonging to TaskCreate
        current_data = {
            key: existing_task[key]
            for key in (
                "title",
                "description",
                "priority",
                "start_date",
                "due_date",
            )
        }

        # Get only fields supplied by the client
        update_data = task_data.model_dump(exclude_unset=True)

        # Merge existing data with incoming changes
        merged_data = {**current_data, **update_data}

        # Validate the complete updated task
        validated_task = TaskCreate.model_validate(merged_data)

        return self.repository.update(
            task_id,
            validated_task.model_dump(),
        )

    def get_all_tasks(
    self,
    skip: int = 0,
    limit: int = 10,
    priority: str | None = None,
    sort_by: str="created_at",
    order: str="desc"
    ):
        return self.repository.get_all(
            skip=skip,
            limit=limit,
            priority=priority,
            sort_by=sort_by,
            order=order
        )

    def replace_task(self, task_id: int, task_data = TaskReplace):
        if self.repository.get_by_id(task_id) is None:
            return None

        return self.repository.replace(
            task_id,
            task_data.model_dump()
        )

    def delete_task(self, task_id: int):
        return self.repository.delete(task_id)