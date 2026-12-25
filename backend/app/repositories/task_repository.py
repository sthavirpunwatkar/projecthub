
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.models.task import Task


class TaskRepository:

    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        task_data: dict,
        user_id: int,
        project_id: int,
    ):
        task = Task(
            **task_data,
            user_id=user_id,
            project_id=project_id,
        )

        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)

        return task

    def get_by_id(self, task_id: int, project_id: int):
        statement = select(Task).where(
            Task.id == task_id,
            Task.project_id == project_id,
        )

        return self.db.scalar(statement)

    def get_all(
        self,
        project_id: int,
        skip=0,
        limit=10,
        priority=None,
        sort_by="created_at",
        order="desc",
    ):
        statement = select(Task).where(
            Task.project_id == project_id
        )

        if priority:
            statement = statement.where(
                Task.priority == priority
            )

        if sort_by == "priority":
            # Rank by importance, not alphabetically
            sort_column = case(
                {"low": 1, "medium": 2, "high": 3},
                value=Task.priority,
            )
        else:
            sort_column = getattr(Task, sort_by)

        # Task.id breaks ties, so pages never skip or repeat a task
        statement = statement.order_by(
            sort_column.desc() if order == "desc"
            else sort_column.asc(),
            Task.id.desc() if order == "desc"
            else Task.id.asc(),
        )

        statement = statement.offset(skip).limit(limit)

        return list(self.db.scalars(statement).all())

    def update(
        self,
        task_id: int,
        project_id: int,
        update_data: dict,
    ):
        task = self.get_by_id(task_id, project_id)

        if task is None:
            return None

        for key, value in update_data.items():
            setattr(task, key, value)

        self.db.commit()
        self.db.refresh(task)

        return task

    def replace(
        self,
        task_id: int,
        project_id: int,
        task_data: dict,
    ):
        task = self.get_by_id(task_id, project_id)

        if task is None:
            return None

        for key, value in task_data.items():
            setattr(task, key, value)

        self.db.commit()
        self.db.refresh(task)

        return task

    def delete(self, task_id: int, project_id: int):
        task = self.get_by_id(task_id, project_id)

        if task is None:
            return False

        self.db.delete(task)
        self.db.commit()

        return True
