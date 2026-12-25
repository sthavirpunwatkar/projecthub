"""make usernames unique regardless of case

Revision ID: b7c41e9d5a20
Revises: 2e858a9f8431
Create Date: 2026-12-26

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7c41e9d5a20'
down_revision: Union[str, Sequence[str], None] = '2e858a9f8431'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    duplicates = op.get_bind().execute(
        sa.text(
            "SELECT lower(username) FROM users "
            "GROUP BY lower(username) HAVING count(*) > 1"
        )
    ).scalars().all()

    if duplicates:
        raise RuntimeError(
            "Rename these usernames, which differ only in case, "
            f"then run the migration again: {', '.join(duplicates)}"
        )

    op.create_index(
        "uq_users_username_lower",
        "users",
        [sa.text("lower(username)")],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_users_username_lower", table_name="users")
