"""add project and assignee to tasks

Revision ID: 2e858a9f8431
Revises: 96db78a480cf
Create Date: 2026-12-24 18:16:35.950521

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2e858a9f8431'
down_revision: Union[str, Sequence[str], None] = '96db78a480cf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add new columns as nullable
    op.add_column(
        "tasks",
        sa.Column("project_id", sa.Integer(), nullable=True),
    )

    op.add_column(
        "tasks",
        sa.Column("assigned_to", sa.Integer(), nullable=True),
    )

    # 2. Create indexes
    op.create_index(
        "ix_tasks_project_id",
        "tasks",
        ["project_id"],
    )

    op.create_index(
        "ix_tasks_assigned_to",
        "tasks",
        ["assigned_to"],
    )

    # 3. Update foreign key constraints
    op.drop_constraint(
        "fk_tasks_user_id_users",
        "tasks",
        type_="foreignkey",
    )

    op.create_foreign_key(
        "fk_tasks_user_id_users",
        "tasks",
        "users",
        ["user_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_foreign_key(
        "fk_tasks_assigned_to_users",
        "tasks",
        "users",
        ["assigned_to"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_foreign_key(
        "fk_tasks_project_id_projects",
        "tasks",
        "projects",
        ["project_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # 4. Create a Personal Tasks project for each user
    # who owns existing tasks.
    connection = op.get_bind()

    user_ids = connection.execute(
        sa.text(
            "SELECT DISTINCT user_id FROM tasks ORDER BY user_id"
        )
    ).scalars().all()

    for user_id in user_ids:

        project_id = connection.execute(
            sa.text("""
                INSERT INTO projects (
                    name,
                    description,
                    created_by
                )
                VALUES (
                    'Personal Tasks',
                    'Automatically created for existing tasks.',
                    :user_id
                )
                RETURNING id
            """),
            {"user_id": user_id},
        ).scalar_one()

        # Make the task creator the project owner
        connection.execute(
            sa.text("""
                INSERT INTO project_members (
                    project_id,
                    user_id,
                    role
                )
                VALUES (
                    :project_id,
                    :user_id,
                    'owner'
                )
            """),
            {
                "project_id": project_id,
                "user_id": user_id,
            },
        )

        # Assign all of this user's existing tasks
        connection.execute(
            sa.text("""
                UPDATE tasks
                SET project_id = :project_id
                WHERE user_id = :user_id
                  AND project_id IS NULL
            """),
            {
                "project_id": project_id,
                "user_id": user_id,
            },
        )

    # 5. Enforce project ownership after migrating existing rows
    op.alter_column(
        "tasks",
        "project_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
    # ### end Alembic commands ###

def downgrade() -> None:
    # Remove new foreign keys
    op.drop_constraint(
        "fk_tasks_project_id_projects",
        "tasks",
        type_="foreignkey",
    )

    op.drop_constraint(
        "fk_tasks_assigned_to_users",
        "tasks",
        type_="foreignkey",
    )

    op.drop_constraint(
        "fk_tasks_user_id_users",
        "tasks",
        type_="foreignkey",
    )

    # Restore original creator foreign key
    op.create_foreign_key(
        "fk_tasks_user_id_users",
        "tasks",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # Remove indexes
    op.drop_index(
        "ix_tasks_assigned_to",
        table_name="tasks",
    )

    op.drop_index(
        "ix_tasks_project_id",
        table_name="tasks",
    )

    # Remove new columns
    op.drop_column("tasks", "assigned_to")
    op.drop_column("tasks", "project_id")
    # ### end Alembic commands ###
