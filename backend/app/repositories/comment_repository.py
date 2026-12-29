from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.comment import Comment


class CommentRepository:

    def __init__(self, db: Session):
        self.db = db

    def commit(self):
        # create() only flushes so comments commit atomically with notifications
        self.db.commit()

    def create(self, content: str, task_id: int, user_id: int):
        comment = Comment(
            content=content,
            task_id=task_id,
            user_id=user_id,
        )

        self.db.add(comment)
        self.db.flush()
        self.db.refresh(comment)

        return comment

    def get_by_id(self, comment_id: int, task_id: int):
        statement = select(Comment).where(
            Comment.id == comment_id,
            Comment.task_id == task_id,
        )

        return self.db.scalar(statement)

    def get_all(self, task_id: int, skip: int, limit: int):
        statement = (
            select(Comment)
            # Load authors in the same query, not one query per comment
            .options(joinedload(Comment.author))
            .where(Comment.task_id == task_id)
            # Comment.id breaks ties, so pages stay stable
            .order_by(Comment.created_at.asc(), Comment.id.asc())
            .offset(skip)
            .limit(limit)
        )

        return list(self.db.scalars(statement).all())

    def update(self, comment: Comment, content: str):
        comment.content = content

        self.db.commit()
        self.db.refresh(comment)

        return comment

    def delete(self, comment: Comment):
        self.db.delete(comment)
        self.db.commit()
