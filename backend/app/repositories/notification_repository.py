from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, joinedload

from app.models.notification import Notification
from app.models.project_member import ProjectMember


class NotificationRepository:

    def __init__(self, db: Session):
        self.db = db

    def add_many(self, notifications: list[Notification]) -> None:
        if not notifications:
            return
        # No commit: notifications must commit atomically with the triggering change
        self.db.add_all(notifications)
        self.db.flush()

    def get_by_id_for_recipient(
        self,
        notification_id: int,
        recipient_id: int,
    ) -> Notification | None:
        statement = (
            select(Notification)
            .options(joinedload(Notification.actor))
            .where(
                Notification.id == notification_id,
                Notification.recipient_id == recipient_id,
            )
        )
        return self.db.scalar(statement)

    def get_for_recipient(
        self,
        recipient_id: int,
        *,
        unread_only: bool = False,
        skip: int = 0,
        limit: int = 10,
    ) -> list[Notification]:
        statement = (
            select(Notification)
            .options(joinedload(Notification.actor))
            .where(Notification.recipient_id == recipient_id)
        )
        if unread_only:
            statement = statement.where(Notification.read_at.is_(None))
        statement = (
            statement.order_by(Notification.id.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(self.db.scalars(statement).all())

    def count_unread(self, recipient_id: int) -> int:
        statement = select(func.count(Notification.id)).where(
            Notification.recipient_id == recipient_id,
            Notification.read_at.is_(None),
        )
        return self.db.scalar(statement) or 0

    def mark_read(
        self,
        notification_id: int,
        recipient_id: int,
        read_at: datetime,
    ) -> Notification | None:
        self.db.execute(
            update(Notification)
            .where(
                Notification.id == notification_id,
                Notification.recipient_id == recipient_id,
                Notification.read_at.is_(None),
            )
            .values(read_at=read_at)
        )
        self.db.commit()
        return self.get_by_id_for_recipient(notification_id, recipient_id)

    def mark_all_read(self, recipient_id: int, read_at: datetime) -> int:
        result = self.db.execute(
            update(Notification)
            .where(
                Notification.recipient_id == recipient_id,
                Notification.read_at.is_(None),
            )
            .values(read_at=read_at)
        )
        self.db.commit()
        return result.rowcount

    def delete_by_id(
        self,
        notification_id: int,
        recipient_id: int,
    ) -> bool:
        result = self.db.execute(
            delete(Notification).where(
                Notification.id == notification_id,
                Notification.recipient_id == recipient_id,
            )
        )
        self.db.commit()
        return result.rowcount > 0

    def filter_member_ids(
        self,
        project_id: int,
        user_ids: set[int],
    ) -> set[int]:
        if not user_ids:
            return set()
        statement = select(ProjectMember.user_id).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id.in_(user_ids),
        )
        return set(self.db.scalars(statement).all())
