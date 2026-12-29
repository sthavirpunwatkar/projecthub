from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.user import User


class Notification(Base):
    __tablename__ = "notifications"

    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('task', 'comment', 'project_member')",
            name="check_notification_resource_type",
        ),
        CheckConstraint(
            "notification_type IN ("
            "'task_assigned', 'task_unassigned', 'task_status_changed', "
            "'comment_added', 'member_added', 'member_role_changed', "
            "'member_removed'"
            ")",
            name="check_notification_type",
        ),
        # Unfiltered listing: newest first per recipient
        Index("ix_notifications_recipient_id_id", "recipient_id", "id"),
        # Unread filtering, unread count and mark-all-read
        Index("ix_notifications_recipient_id_read_at", "recipient_id", "read_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    recipient_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    actor_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )

    resource_type: Mapped[str] = mapped_column(String(20), nullable=False)

    # Deliberately not a foreign key: notifications outlive deleted resources
    resource_id: Mapped[int] = mapped_column(nullable=False)

    notification_type: Mapped[str] = mapped_column(String(30), nullable=False)

    title: Mapped[str] = mapped_column(String(120), nullable=False)

    message: Mapped[str] = mapped_column(String(500), nullable=False)

    # Single source of truth for read state (NULL means unread)
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    actor: Mapped["User"] = relationship(foreign_keys=[actor_id])

    @property
    def is_read(self) -> bool:
        return self.read_at is not None
