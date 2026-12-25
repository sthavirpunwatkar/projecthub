from datetime import date, timedelta

import pytest

TASKS_URL = "/api/v1/tasks/"


def task_body(title: str) -> dict:
    return {
        "title": title,
        "due_date": (date.today() + timedelta(days=7)).isoformat(),
    }


@pytest.fixture
def viewer_setup(client, user_factory):
    """A project with one task, its owner, and a second user added as viewer."""
    owner = user_factory("owner_user")
    viewer = user_factory("viewer_user")

    response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Shared Project"},
    )
    assert response.status_code == 201
    project_id = response.json()["id"]

    response = client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=owner["headers"],
        json={"user_id": viewer["id"], "role": "viewer"},
    )
    assert response.status_code == 201
    assert response.json()["role"] == "viewer"

    response = client.post(
        TASKS_URL,
        headers=owner["headers"],
        params={"project_id": project_id},
        json=task_body("Original task"),
    )
    assert response.status_code == 201

    return {
        "owner": owner,
        "viewer": viewer,
        "task": response.json(),
        "params": {"project_id": project_id},
    }


def test_viewer_can_get_and_list_tasks(client, viewer_setup):
    headers = viewer_setup["viewer"]["headers"]
    params = viewer_setup["params"]
    task = viewer_setup["task"]

    response = client.get(
        f"{TASKS_URL}{task['id']}", headers=headers, params=params
    )
    assert response.status_code == 200
    assert response.json() == task

    response = client.get(TASKS_URL, headers=headers, params=params)
    assert response.status_code == 200
    assert response.json() == [task]


@pytest.mark.parametrize(
    "method, targets_task, body",
    [
        ("POST", False, task_body("Viewer task")),
        ("PATCH", True, {"title": "Changed by viewer"}),
        ("PUT", True, task_body("Replaced by viewer")),
        ("DELETE", True, None),
    ],
    ids=["create", "update", "replace", "delete"],
)
def test_viewer_cannot_modify_tasks(
    client, viewer_setup, method, targets_task, body
):
    params = viewer_setup["params"]
    task = viewer_setup["task"]
    url = f"{TASKS_URL}{task['id']}" if targets_task else TASKS_URL

    response = client.request(
        method,
        url,
        headers=viewer_setup["viewer"]["headers"],
        params=params,
        json=body,
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Viewers cannot modify project tasks"

    # The refused request must leave the project's tasks untouched
    response = client.get(
        TASKS_URL,
        headers=viewer_setup["owner"]["headers"],
        params=params,
    )
    assert response.json() == [task]
