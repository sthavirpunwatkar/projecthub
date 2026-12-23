from app.core.security import create_access_token
import time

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
    assert data["start_date"] == time.strftime("%Y-%m-%d")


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


def test_user_cannot_access_another_users_task(client):
    # Register User A
    user_a_response = client.post(
        "/api/v1/users/register",
        json={
            "username": "user_a",
            "email": "user_a@example.com",
            "password": "Password@123",
        },
    )
    assert user_a_response.status_code == 201
    user_a_id = user_a_response.json()["id"]

    # Register User B
    user_b_response = client.post(
        "/api/v1/users/register",
        json={
            "username": "user_b",
            "email": "user_b@example.com",
            "password": "Password@123",
        },
    )
    assert user_b_response.status_code == 201
    user_b_id = user_b_response.json()["id"]

    # Generate JWT tokens
    token_a = create_access_token({"sub": str(user_a_id)})
    token_b = create_access_token({"sub": str(user_b_id)})

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User A creates a task
    task_response = client.post(
        "/api/v1/tasks/",
        headers=headers_a,
        json={
            "title": "User A private task",
            "priority": "high",
            "due_date": "2026-12-25",
        },
    )
    assert task_response.status_code == 201
    task_id = task_response.json()["id"]

    # User B tries to read User A's task
    get_response = client.get(
        f"/api/v1/tasks/{task_id}",
        headers=headers_b,
    )
    assert get_response.status_code == 404

    # User B tries to update User A's task
    update_response = client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers_b,
        json={"title": "Hacked task"},
    )
    assert update_response.status_code == 404

    # User B tries to delete User A's task
    delete_response = client.delete(
        f"/api/v1/tasks/{task_id}",
        headers=headers_b,
    )
    assert delete_response.status_code == 404

    # Confirm User A still owns the original task
    owner_response = client.get(
        f"/api/v1/tasks/{task_id}",
        headers=headers_a,
    )
    assert owner_response.status_code == 200
    assert owner_response.json()["title"] == "User A private task"