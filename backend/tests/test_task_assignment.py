from datetime import date, timedelta

import pytest

from app.models.user import User

TASKS_URL = "/api/v1/tasks/"
REFUSED = "User cannot be assigned to tasks in this project"


def task_body(title: str = "Assignable task") -> dict:
    return {
        "title": title,
        "due_date": (date.today() + timedelta(days=7)).isoformat(),
    }


@pytest.fixture
def team(client, user_factory):
    """A project with every role, one outsider and one unassigned task."""
    users = {
        name: user_factory(f"{name}_user")
        for name in ("owner", "admin", "member", "viewer", "outsider")
    }
    owner = users["owner"]["headers"]

    project_id = client.post(
        "/api/v1/projects/", headers=owner, json={"name": "Team"}
    ).json()["id"]

    for role in ("admin", "member", "viewer"):
        response = client.post(
            f"/api/v1/projects/{project_id}/members",
            headers=owner,
            json={"user_id": users[role]["id"], "role": role},
        )
        assert response.status_code == 201

    response = client.post(
        TASKS_URL,
        headers=owner,
        params={"project_id": project_id},
        json=task_body(),
    )
    assert response.status_code == 201

    return {**users, "project_id": project_id, "task": response.json()}


def assign(client, team, actor: str, body: dict, project_id: int | None = None):
    return client.patch(
        f"{TASKS_URL}{team['task']['id']}/assignee",
        headers=team[actor]["headers"],
        params={"project_id": project_id or team["project_id"]},
        json=body,
    )


def current_assignee(client, team):
    response = client.get(
        f"{TASKS_URL}{team['task']['id']}",
        headers=team["owner"]["headers"],
        params={"project_id": team["project_id"]},
    )
    return response.json()["assigned_to"]


def test_new_task_is_unassigned(team):
    assert team["task"]["assigned_to"] is None


@pytest.mark.parametrize("actor", ["owner", "admin", "member"])
def test_can_assign_reassign_and_unassign(client, team, actor):
    for assignee_id in (team["member"]["id"], team["admin"]["id"], None):
        response = assign(client, team, actor, {"user_id": assignee_id})

        assert response.status_code == 200
        assert response.json()["assigned_to"] == assignee_id
        assert current_assignee(client, team) == assignee_id


@pytest.mark.parametrize("assignee", ["viewer", "outsider", "missing"])
def test_invalid_assignee_is_rejected(client, team, assignee):
    assignee_id = 999999 if assignee == "missing" else team[assignee]["id"]

    response = assign(client, team, "owner", {"user_id": assignee_id})

    assert response.status_code == 400
    assert response.json() == {"detail": REFUSED}
    assert current_assignee(client, team) is None


def test_inactive_user_cannot_be_assigned(client, team, db_session):
    db_session.get(User, team["member"]["id"]).is_active = False
    db_session.commit()

    response = assign(
        client, team, "owner", {"user_id": team["member"]["id"]}
    )

    assert response.status_code == 400
    assert current_assignee(client, team) is None


@pytest.mark.parametrize("actor, expected", [("viewer", 403), ("outsider", 404)])
def test_unauthorized_users_cannot_assign(client, team, actor, expected):
    response = assign(client, team, actor, {"user_id": team["member"]["id"]})

    assert response.status_code == expected
    assert current_assignee(client, team) is None


def test_task_cannot_be_reached_through_another_project(client, team):
    other_id = client.post(
        "/api/v1/projects/",
        headers=team["outsider"]["headers"],
        json={"name": "Other project"},
    ).json()["id"]

    response = assign(
        client,
        team,
        "outsider",
        {"user_id": team["outsider"]["id"]},
        project_id=other_id,
    )

    assert response.status_code == 404
    assert current_assignee(client, team) is None


@pytest.mark.parametrize("body", [{}, {"user_id": 0}, {"assignee": 1}])
def test_malformed_body_is_rejected(client, team, body):
    assert assign(client, team, "owner", body).status_code == 422


def test_editing_a_task_keeps_its_assignee(client, team):
    member_id = team["member"]["id"]
    assign(client, team, "owner", {"user_id": member_id})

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
        assert response.json()["assigned_to"] == member_id


def test_assignee_cannot_be_set_when_creating_a_task(client, team):
    response = client.post(
        TASKS_URL,
        headers=team["owner"]["headers"],
        params={"project_id": team["project_id"]},
        json={**task_body(), "assigned_to": team["member"]["id"]},
    )

    assert response.status_code == 422
