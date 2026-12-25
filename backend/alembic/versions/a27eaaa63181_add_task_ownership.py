"""add task ownership

Revision ID: a27eaaa63181
Revises: cf94ba91019e
Create Date: 2026-12-21 22:31:16.579048

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a27eaaa63181'
down_revision: Union[str, Sequence[str], None] = 'cf94ba91019e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add user_id temporarily as nullable
    op.add_column(
        "tasks",
        sa.Column("user_id", sa.Integer(), nullable=True),
    )

    # 2. Assign existing tasks to the earliest registered user
    op.execute(
        "UPDATE tasks SET user_id = (SELECT MIN(id) FROM users) "
        "WHERE user_id IS NULL"
    )

    # 3. Make user_id mandatory
    op.alter_column(
        "tasks",
        "user_id",
        existing_type=sa.Integer(),
        nullable=False,
    )

    # 4. Create index
    op.create_index(
        op.f("ix_tasks_user_id"),
        "tasks",
        ["user_id"],
        unique=False,
    )

    # 5. Create foreign key
    op.create_foreign_key(
        "fk_tasks_user_id_users",
        "tasks",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    # ### end Alembic commands ###


def downgrade() -> None:
    op.drop_constraint(
        "fk_tasks_user_id_users",
        "tasks",
        type_="foreignkey",
    )

    op.drop_index(
        op.f("ix_tasks_user_id"),
        table_name="tasks",
    )

    op.drop_column("tasks", "user_id")
    # ### end Alembic commands ###
