"""Migration tests. Each one starts from an empty PostgreSQL schema."""
import pytest
from alembic import command
from sqlalchemy import inspect, text

from app.core.database import engine


def _rows(sql: str):
    with engine.connect() as connection:
        return [tuple(row) for row in connection.execute(text(sql))]


def _execute(sql: str):
    with engine.begin() as connection:
        connection.execute(text(sql))


def _add_user(user_id: int, username: str):
    _execute(
        "INSERT INTO users (id, username, email, hashed_password, is_active) "
        f"VALUES ({user_id}, '{username}', '{user_id}@example.com', 'x', true)"
    )


def test_upgrade_downgrade_upgrade(empty_database):
    command.upgrade(empty_database, "head")
    command.downgrade(empty_database, "base")

    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}

    command.upgrade(empty_database, "head")


def test_models_match_migrations(empty_database):
    command.upgrade(empty_database, "head")

    # Raises if the models have changes that no migration covers
    command.check(empty_database)

    assert _rows(
        "SELECT 1 FROM pg_indexes "
        "WHERE indexname = 'uq_users_username_lower'"
    ) == [(1,)]


def test_ownerless_tasks_go_to_earliest_user(empty_database):
    command.upgrade(empty_database, "cf94ba91019e")
    _add_user(7, "first_user")
    _add_user(8, "second_user")
    _execute(
        "INSERT INTO tasks (title, priority, start_date, due_date) "
        "VALUES ('Old task', 'low', '2026-01-01', '2026-01-02')"
    )

    command.upgrade(empty_database, "head")

    assert _rows("SELECT user_id FROM tasks") == [(7,)]


def test_existing_tasks_move_to_personal_projects(empty_database):
    command.upgrade(empty_database, "96db78a480cf")
    _add_user(1, "ann")
    _add_user(2, "ben")

    for user_id in (1, 1, 2):
        _execute(
            "INSERT INTO tasks "
            "(title, priority, start_date, due_date, user_id) "
            "VALUES ('Old task', 'low', '2026-01-01', '2026-01-02', "
            f"{user_id})"
        )

    command.upgrade(empty_database, "head")

    rows = _rows(
        "SELECT t.user_id, p.name, p.created_by, m.user_id, m.role "
        "FROM tasks t "
        "JOIN projects p ON p.id = t.project_id "
        "JOIN project_members m ON m.project_id = p.id "
        "ORDER BY t.id"
    )

    assert rows == [
        (user_id, "Personal Tasks", user_id, user_id, "owner")
        for user_id in (1, 1, 2)
    ]
    assert _rows("SELECT count(*) FROM projects") == [(2,)]


def test_existing_tasks_get_todo_status(empty_database):
    command.upgrade(empty_database, "cf94ba91019e")
    _add_user(1, "ann")
    _execute(
        "INSERT INTO tasks (title, priority, start_date, due_date) "
        "VALUES ('Old task', 'low', '2026-01-01', '2026-01-02')"
    )

    command.upgrade(empty_database, "head")

    assert _rows("SELECT title, status FROM tasks") == [("Old task", "todo")]


def test_username_migration_reports_case_duplicates(empty_database):
    command.upgrade(empty_database, "2e858a9f8431")
    _add_user(1, "Alice")
    _add_user(2, "alice")

    with pytest.raises(RuntimeError, match="differ only in case"):
        command.upgrade(empty_database, "head")
