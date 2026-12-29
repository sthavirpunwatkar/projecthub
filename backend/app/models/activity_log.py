from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.user import User


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    __table_args__ = (
        # Matches the listing query: one project's history, newest first
        Index("ix_activity_logs_project_id_id", "project_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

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

    # Deliberately not a foreign key: history must outlive the resource
    resource_id: Mapped[int] = mapped_column(nullable=False)

    action: Mapped[str] = mapped_column(String(30), nullable=False)

    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    actor: Mapped["User"] = relationship()
