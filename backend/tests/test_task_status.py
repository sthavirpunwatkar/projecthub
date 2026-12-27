from datetime import date, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

TASKS_URL = "/api/v1/tasks/"

# How to get a new task into each status
PATHS = {
    "todo": [],
    "in_progress": ["in_progress"],
    "in_review": ["in_progress", "in_review"],
    "completed": ["in_progress", "in_review", "completed"],
}

ALLOWED = {
    ("todo", "in_progress"),
    ("in_progress", "todo"),
    ("in_progress", "in_review"),
    ("in_review", "in_progress"),
    ("in_review", "completed"),
    ("completed", "in_progress"),
}


def task_body(title: str = "Workflow task", **fields) -> dict:
    return {
        "title": title,
        "due_date": (date.today() + timedelta(days=7)).isoformat(),
        **fields,
    }


def create_task(client, team, **fields) -> dict:
    response = client.post(
        TASKS_URL,
        headers=team["owner"]["headers"],
        params={"project_id": team["project_id"]},
        json=task_body(**fields),
    )
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def team(client, user_factory):
    """A project with every role, one outsider and one new task."""
    users = {
        name: user_factory(f"{name}_user")
        for name in ("owner", "admin", "member", "viewer", "outsider")
    }
    owner = users["owner"]["headers"]

    project_id = client.post(
        "/api/v1/projects/", headers=owner, json={"name": "Workflow"}
    ).json()["id"]

    for role in ("admin", "member", "viewer"):
        response = client.post(
            f"/api/v1/projects/{project_id}/members",
            headers=owner,
            json={"user_id": users[role]["id"], "role": role},
        )
        assert response.status_code == 201

    team = {**users, "project_id": project_id}
    team["task"] = create_task(client, team)
    return team


def change(client, team, status, actor="owner", task_id=None, project_id=None):
    return client.patch(
        f"{TASKS_URL}{task_id or team['task']['id']}/status",
        headers=team[actor]["headers"],
        params={"project_id": project_id or team["project_id"]},
        json={"status": status},
    )


def move_to(client, team, target, task_id=None):
    for step in PATHS[target]:
        assert change(client, team, step, task_id=task_id).status_code == 200


def current_status(client, team) -> str:
    response = client.get(
        f"{TASKS_URL}{team['task']['id']}",
        headers=team["owner"]["headers"],
        params={"project_id": team["project_id"]},
    )
    return response.json()["status"]


def list_tasks(client, team, actor="owner", **params):
    return client.get(
        TASKS_URL,
        headers=team[actor]["headers"],
        params={"project_id": team["project_id"], **params},
    )


# --- Transitions ---

def test_new_task_is_todo(team):
    assert team["task"]["status"] == "todo"


@pytest.mark.parametrize("new", PATHS)
@pytest.mark.parametrize("current", PATHS)
def test_transitions(client, team, current, new):
    move_to(client, team, current)

    response = change(client, team, new)

    if current == new or (current, new) in ALLOWED:
        assert response.status_code == 200
        assert response.json()["status"] == new
        assert current_status(client, team) == new
    else:
        assert response.status_code == 409
        assert response.json() == {
            "detail": f"Cannot move a task from '{current}' to '{new}'"
        }
        assert current_status(client, team) == current


# --- Invalid input ---

@pytest.mark.parametrize(
    "body",
    [
        {"status": "done"},
        {"status": "TODO"},
        {"status": ""},
        {"status": None},
        {},
        {"status": "in_progress", "title": "Sneaky"},
    ],
)
def test_invalid_status_body_is_rejected(client, team, body):
    response = client.patch(
        f"{TASKS_URL}{team['task']['id']}/status",
        headers=team["owner"]["headers"],
        params={"project_id": team["project_id"]},
        json=body,
    )

    assert response.status_code == 422
    assert current_status(client, team) == "todo"


@pytest.mark.parametrize("method", ["POST", "PATCH", "PUT"])
def test_other_endpoints_cannot_set_status(client, team, method):
    url = TASKS_URL
    if method != "POST":
        url += str(team["task"]["id"])

    response = client.request(
        method,
        url,
        headers=team["owner"]["headers"],
        params={"project_id": team["project_id"]},
        json=task_body(status="completed"),
    )

    assert response.status_code == 422
    assert current_status(client, team) == "todo"


def test_editing_a_task_keeps_its_status(client, team):
    move_to(client, team, "in_review")

    for method, body in (
        ("PATCH", {"title": "Renamed task"}),
        ("PUT", task_body("Replaced task")),
    ):
        response = client.request(
            method,
            f"{TASKS_URL}{team['task']['id']}",
            headers=team["owner"]["headers"],
            params={"project_id": team["project_id"]},
            json=body,
        )

        assert response.status_code == 200
        assert response.json()["status"] == "in_review"


# --- Authorization ---

@pytest.mark.parametrize("actor", ["owner", "admin", "member"])
def test_writers_can_change_status(client, team, actor):
    response = change(client, team, "in_progress", actor=actor)

    assert response.status_code == 200


@pytest.mark.parametrize("actor, expected", [("viewer", 403), ("outsider", 404)])
def test_others_cannot_change_status(client, team, actor, expected):
    response = change(client, team, "in_progress", actor=actor)

    assert response.status_code == expected
    assert current_status(client, team) == "todo"


def test_changing_status_requires_authentication(client, team):
    response = client.patch(
        f"{TASKS_URL}{team['task']['id']}/status",
        params={"project_id": team["project_id"]},
        json={"status": "in_progress"},
    )

    assert response.status_code == 401


def test_task_cannot_be_reached_through_another_project(client, team):
    other_id = client.post(
        "/api/v1/projects/",
        headers=team["outsider"]["headers"],
        json={"name": "Other project"},
    ).json()["id"]

    response = change(
        client, team, "in_progress", actor="outsider", project_id=other_id
    )

    assert response.status_code == 404
    assert current_status(client, team) == "todo"


def test_missing_task(client, team):
    response = change(client, team, "in_progress", task_id=999999)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "TASK_NOT_FOUND"


# --- Filtering ---

@pytest.mark.parametrize("wanted", PATHS)
def test_filter_by_status(client, team, wanted):
    ids = {"todo": team["task"]["id"]}
    for status in ("in_progress", "in_review", "completed"):
        ids[status] = create_task(client, team)["id"]
        move_to(client, team, status, task_id=ids[status])

    response = list_tasks(client, team, status=wanted)

    assert response.status_code == 200
    assert [task["id"] for task in response.json()] == [ids[wanted]]


def test_status_filter_combines_with_priority_and_pagination(client, team):
    high = [create_task(client, team, priority="high")["id"] for _ in range(2)]
    started = create_task(client, team, priority="high")["id"]
    move_to(client, team, "in_progress", task_id=started)

    params = {"status": "todo", "priority": "high", "order": "asc", "limit": 1}
    pages = [
        list_tasks(client, team, skip=skip, **params).json()
        for skip in (0, 1, 2)
    ]

    assert [[task["id"] for task in page] for page in pages] == [
        [high[0]],
        [high[1]],
        [],
    ]


@pytest.mark.parametrize("value", ["done", "TODO"])
def test_invalid_status_filter_is_rejected(client, team, value):
    assert list_tasks(client, team, status=value).status_code == 422


def test_status_filter_respects_project_access(client, team):
    viewer = list_tasks(client, team, actor="viewer", status="todo")
    outsider = list_tasks(client, team, actor="outsider", status="todo")

    assert viewer.status_code == 200
    assert len(viewer.json()) == 1
    assert outsider.status_code == 404


# --- Database safety net ---

def test_database_rejects_unknown_status(team, db_session):
    with pytest.raises(IntegrityError):
        db_session.execute(text("UPDATE tasks SET status = 'done'"))

    db_session.rollback()
