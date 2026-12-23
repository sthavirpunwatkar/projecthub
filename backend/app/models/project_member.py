from datetime import datetime

from sqlalchemy import (String, DateTime, ForeignKey, UniqueConstraint, CheckConstraint,func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ProjectMember(Base):
    __tablename__ = "project_members"

    __table_args__ = (
    UniqueConstraint(
        "project_id",
        "user_id",
        name="uq_project_member",
    ),
    CheckConstraint(
        "role IN ('owner', 'admin', 'member', 'viewer')",
        name="check_project_member_role",
    ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True,
    )

    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="member",
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    project: Mapped["Project"] = relationship(
        back_populates="members"
    )

    user: Mapped["User"] = relationship(
        back_populates="project_members"
    )