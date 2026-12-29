from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.task import Task
from app.models.user import User


class TaskAttachment(Base):
    __tablename__ = "attachments"

    __table_args__ = (
        UniqueConstraint(
            "stored_filename",
            name="uq_attachments_stored_filename",
        ),
        CheckConstraint(
            "file_size > 0",
            name="check_attachment_file_size",
        ),
        # Matches the listing query: one task's attachments, newest first
        Index("ix_attachments_task_id_id", "task_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False,
    )

    uploaded_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)

    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)

    # Relative storage key only; never exposed in API responses
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)

    content_type: Mapped[str] = mapped_column(String(100), nullable=False)

    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    task: Mapped["Task"] = relationship()

    uploader: Mapped["User"] = relationship(foreign_keys=[uploaded_by])
