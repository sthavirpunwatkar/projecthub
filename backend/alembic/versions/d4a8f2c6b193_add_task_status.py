"""add task status

Revision ID: d4a8f2c6b193
Revises: b7c41e9d5a20
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd4a8f2c6b193'
down_revision: Union[str, Sequence[str], None] = 'b7c41e9d5a20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The server default also fills every existing row, so NOT NULL is safe
    op.add_column(
        "tasks",
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="todo",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "check_task_status",
        "tasks",
        "status IN ('todo', 'in_progress', 'in_review', 'completed')",
    )


def downgrade() -> None:
    # Saved statuses are lost
    op.drop_constraint("check_task_status", "tasks", type_="check")
    op.drop_column("tasks", "status")
