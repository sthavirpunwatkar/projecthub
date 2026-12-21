
def test_create_task(authenticated_client):
    response = authenticated_client.post(
        "/api/v1/tasks/",
        json={
            "title": "Build ProjectHub",
            "description": "Implement database integration",
            "priority": "high",
            "due_date": "2026-12-25",
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] is not None
    assert data["title"] == "Build ProjectHub"
    assert data["priority"] == "high"
    assert data["start_date"] == "2026-12-21"


def test_get_task(authenticated_client):
    create_response = authenticated_client.post(
        "/api/v1/tasks/",
        json={
            "title": "Test database",
            "priority": "medium",
            "due_date": "2026-12-25",
        },
    )

    task_id = create_response.json()["id"]

    response = authenticated_client.get(f"/api/v1/tasks/{task_id}")

    assert response.status_code == 200
    assert response.json()["title"] == "Test database"


def test_get_missing_task(authenticated_client):
    response = authenticated_client.get("/api/v1/tasks/999")

    assert response.status_code == 404

    data = response.json()

    assert data["success"] is False
    assert data["error"]["code"] == "TASK_NOT_FOUND"


def test_update_task(authenticated_client):
    create_response = authenticated_client.post(
        "/api/v1/tasks/",
        json={
            "title": "Initial title",
            "priority": "low",
            "due_date": "2026-12-25",
        },
    )

    task_id = create_response.json()["id"]

    response = authenticated_client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"title": "Updated title"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Updated title"
    assert response.json()["priority"] == "low"


def test_delete_task(authenticated_client):
    create_response = authenticated_client.post(
        "/api/v1/tasks/",
        json={
            "title": "Task to delete",
            "priority": "medium",
            "due_date": "2026-12-25",
        },
    )

    task_id = create_response.json()["id"]

    response = authenticated_client.delete(f"/api/v1/tasks/{task_id}")

    assert response.status_code == 204

    get_response = authenticated_client.get(f"/api/v1/tasks/{task_id}")

    assert get_response.status_code == 404
