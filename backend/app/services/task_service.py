
from app.repositories.task_repository import TaskRepository
from app.schemas.task import TaskCreate, TaskUpdate


class TaskService:

    def __init__(self, repository: TaskRepository):
        self.repository = repository

    def create_task(self, task_data: TaskCreate, user_id: int):
        return self.repository.create(
        task_data.model_dump(),
        user_id=user_id,
        )

    def get_task(self, task_id: int, user_id: int):
        return self.repository.get_by_id(task_id, user_id)

    def get_all_tasks(
        self,
        user_id: int,
        skip=0,
        limit=10,
        priority=None,
        sort_by="created_at",
        order="desc",
    ):
        return self.repository.get_all(
            user_id=user_id,
            skip=skip,
            limit=limit,
            priority=priority,
            sort_by=sort_by,
            order=order,
        )

    def update_task(
        self,
        task_id: int,
        user_id: int,
        task_data: TaskUpdate,
    ):
        existing_task = self.repository.get_by_id(task_id, user_id)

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
            user_id,
            validated_task.model_dump(),
    )

    def replace_task(self, task_id: int, user_id: int, task_data: TaskCreate):
        existing_task = self.repository.get_by_id(task_id, user_id)

        if existing_task is None:
            return None

        return self.repository.replace(
            task_id,
            user_id,
            task_data.model_dump(),
    )

    def delete_task(self, task_id: int, user_id: int):
        return self.repository.delete(task_id, user_id)
