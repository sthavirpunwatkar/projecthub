
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.models.project_member import ProjectMember
from app.models.task import Task


class TaskRepository:

    def __init__(self, db: Session):
        self.db = db

    def commit(self):
        # Write methods only flush; the service decides when to commit
        self.db.commit()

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
        self.db.flush()
        self.db.refresh(task)

        return task

    def get_by_id(
        self,
        task_id: int,
        project_id: int,
        for_update: bool = False,
    ):
        statement = select(Task).where(
            Task.id == task_id,
            Task.project_id == project_id,
        )

        if for_update:
            # Lock the row until commit, so status and assignee changes run one at a time
            statement = statement.with_for_update().execution_options(
                populate_existing=True
            )

        return self.db.scalar(statement)

    def get_by_id_unchecked(
        self,
        task_id: int,
        *,
        for_share: bool = False,
    ) -> Task | None:
        # Caller must immediately verify project membership on task.project_id
        statement = select(Task).where(Task.id == task_id)
        if for_share:
            statement = statement.with_for_update(read=True).execution_options(
                populate_existing=True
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
        status=None,
    ):
        statement = select(Task).where(
            Task.project_id == project_id
        )

        if priority:
            statement = statement.where(
                Task.priority == priority
            )

        if status:
            statement = statement.where(
                Task.status == status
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

    def get_assigned_to(self, user_id: int, skip: int, limit: int):
        statement = (
            select(Task)
            # Only projects the user still belongs to
            .join(
                ProjectMember,
                ProjectMember.project_id == Task.project_id,
            )
            .where(
                ProjectMember.user_id == user_id,
                Task.assigned_to == user_id,
            )
            .order_by(Task.due_date.asc(), Task.id.asc())
            .offset(skip)
            .limit(limit)
        )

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

        self.db.flush()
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

        self.db.flush()
        self.db.refresh(task)

        return task

    def set_assignee(self, task: Task, user_id: int | None):
        task.assigned_to = user_id

        self.db.flush()
        self.db.refresh(task)

        return task

    def set_status(self, task: Task, status: str):
        task.status = status

        self.db.flush()
        self.db.refresh(task)

        return task

    def delete(self, task_id: int, project_id: int):
        task = self.get_by_id(task_id, project_id)

        if task is None:
            return False

        self.db.delete(task)
        self.db.flush()

        return True
