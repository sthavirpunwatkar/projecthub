
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.task import Task


class TaskRepository:

    def __init__(self, db: Session):
        self.db = db

    def create(self, task_data: dict):
        task = Task(**task_data)

        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)

        return task

    def get_by_id(self, task_id: int):
        statement = select(Task).where(Task.id == task_id)

        return self.db.scalar(statement)

    def get_all(
        self,
        skip: int = 0,
        limit: int = 10,
        priority: str | None = None,
        sort_by: str = "created_at",
        order: str = "desc",
    ):
        statement = select(Task)

        if priority:
            statement = statement.where(Task.priority == priority)

        sort_column = getattr(Task, sort_by)

        if order == "desc":
            statement = statement.order_by(sort_column.desc())
        else:
            statement = statement.order_by(sort_column.asc())

        statement = statement.offset(skip).limit(limit)

        return list(self.db.scalars(statement).all())

    def update(self, task_id: int, update_data: dict):
        task = self.get_by_id(task_id)

        if task is None:
            return None

        for key, value in update_data.items():
            setattr(task, key, value)

        self.db.commit()
        self.db.refresh(task)

        return task

    def replace(self, task_id: int, task_data: dict):
        task = self.get_by_id(task_id)

        if task is None:
            return None

        for key, value in task_data.items():
            setattr(task, key, value)

        self.db.commit()
        self.db.refresh(task)

        return task

    def delete(self, task_id: int):
        task = self.get_by_id(task_id)

        if task is None:
            return False

        self.db.delete(task)
        self.db.commit()

        return True
