from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.models.attachment import TaskAttachment


class AttachmentRepository:

    def __init__(self, db: Session):
        self.db = db

    def add_many(self, attachments: list[TaskAttachment]) -> list[TaskAttachment]:
        # Flush only: service commits after all files are safely persisted
        self.db.add_all(attachments)
        self.db.flush()
        return attachments

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def get_by_id_with_task(self, attachment_id: int) -> TaskAttachment | None:
        statement = (
            select(TaskAttachment)
            .options(
                joinedload(TaskAttachment.task),
                joinedload(TaskAttachment.uploader),
            )
            .where(TaskAttachment.id == attachment_id)
        )
        return self.db.scalar(statement)

    def get_by_task(
        self,
        task_id: int,
        *,
        skip: int = 0,
        limit: int = 10,
    ) -> list[TaskAttachment]:
        statement = (
            select(TaskAttachment)
            .options(joinedload(TaskAttachment.uploader))
            .where(TaskAttachment.task_id == task_id)
            .order_by(TaskAttachment.id.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(self.db.scalars(statement).all())

    def delete_by_id(self, attachment_id: int) -> str | None:
        statement = (
            delete(TaskAttachment)
            .where(TaskAttachment.id == attachment_id)
            .returning(TaskAttachment.file_path)
        )
        file_path = self.db.scalar(statement)
        self.db.commit()
        return file_path
