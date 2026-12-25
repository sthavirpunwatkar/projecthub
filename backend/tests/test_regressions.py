from datetime import date, timedelta


def _project(client, headers):
    response = client.post(
        "/api/v1/projects/", headers=headers, json={"name": "Regression"}
    )
    return response.json()["id"]


def _task(client, headers, project_id, **fields):
    body = {
        "title": "A task",
        "due_date": (date.today() + timedelta(days=7)).isoformat(),
        **fields,
    }
    return client.post(
        "/api/v1/tasks/",
        headers=headers,
        params={"project_id": project_id},
        json=body,
    )


def test_bad_dates_on_create_return_422(client, user_factory):
    headers = user_factory("dates_user")["headers"]
    project_id = _project(client, headers)

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    response = _task(client, headers, project_id, due_date=yesterday)

    assert response.status_code == 422


def test_invalid_patch_returns_422(client, user_factory):
    headers = user_factory("patch_user")["headers"]
    project_id = _project(client, headers)
    task_id = _task(client, headers, project_id).json()["id"]
    url = f"/api/v1/tasks/{task_id}?project_id={project_id}"
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    for body in ({"title": None}, {"due_date": yesterday}):
        response = client.patch(url, headers=headers, json=body)
        assert response.status_code == 422

    response = client.patch(url, headers=headers, json={"priority": "HIGH"})
    assert response.json()["priority"] == "high"


def test_priority_sorts_by_importance(client, user_factory):
    headers = user_factory("sort_user")["headers"]
    project_id = _project(client, headers)

    for priority in ("medium", "low", "high"):
        _task(client, headers, project_id, priority=priority)

    response = client.get(
        "/api/v1/tasks/",
        headers=headers,
        params={"project_id": project_id, "sort_by": "priority"},
    )

    assert [t["priority"] for t in response.json()] == ["high", "medium", "low"]


def test_username_cannot_be_an_email(client):
    response = client.post(
        "/api/v1/users/register",
        json={
            "username": "victim@example.com",
            "email": "attacker@example.com",
            "password": "TestPassword@123",
        },
    )

    assert response.status_code == 422


def test_repeated_failed_logins_are_blocked(client):
    data = {"username": "nobody_here", "password": "wrong-password"}

    for _ in range(5):
        response = client.post("/api/v1/users/login", data=data)
        assert response.status_code == 401

    response = client.post("/api/v1/users/login", data=data)
    assert response.status_code == 429
