from app.core.security import create_access_token
from datetime import date,timedelta
import pytest
from datetime import date, timedelta

#creating projectid and task id for all tests
@pytest.fixture
def project_id(authenticated_client):
    response = authenticated_client.post(
        "/api/v1/projects/",
        json={"name": "Test Project"},
    )

    assert response.status_code == 201
    return response.json()["id"]

@pytest.fixture
def task_id(authenticated_client, project_id):
    response = authenticated_client.post(
        "/api/v1/tasks/",
        params={"project_id": project_id},
        json={
            "title": "Test Task",
            "priority": "medium",
            "due_date": (date.today() + timedelta(days=7)).isoformat(),
        },
    )

    assert response.status_code == 201
    return response.json()["id"]



def test_create_task(authenticated_client,project_id):
    response = authenticated_client.post(
        "/api/v1/tasks/",
        params={"project_id": project_id},
        json={
            "title": "Build ProjectHub",
            "description": "Implement database integration",
            "priority": "high",
            "due_date": (date.today() + timedelta(days=7)).isoformat(),
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] is not None
    assert data["title"] == "Build ProjectHub"
    assert data["priority"] == "high"
    assert data["start_date"] == date.today().isoformat()



def test_get_task(authenticated_client, project_id,task_id):
    response = authenticated_client.get(
        f"/api/v1/tasks/{task_id}",
        params={"project_id": project_id},

    )

    assert response.status_code == 200
    assert response.json()["title"] == "Test Task"

def test_get_missing_task(authenticated_client, project_id):
    response = authenticated_client.get(
        "/api/v1/tasks/999",
        params={"project_id":project_id}
        )

    assert response.status_code == 404

    data = response.json()

    assert data["success"] is False
    assert data["error"]["code"] == "TASK_NOT_FOUND"


def test_update_task(authenticated_client, project_id, task_id):
    response = authenticated_client.patch(
        f"/api/v1/tasks/{task_id}",
        params={"project_id": project_id},
        json={"title": "Updated title"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Updated title"
    assert response.json()["priority"] == "medium"

def test_delete_task(authenticated_client,project_id, task_id):
    response = authenticated_client.delete(
        f"/api/v1/tasks/{task_id}",
        params={
            "project_id":project_id
        },
    )

    assert response.status_code == 204

    get_response = authenticated_client.get(f"/api/v1/tasks/{task_id}",params={"project_id":project_id})

    assert get_response.status_code == 404

def test_get_all_tasks(authenticated_client, project_id, task_id):
    response = authenticated_client.get(
        "/api/v1/tasks/",
        params={
            "project_id": project_id,
            "limit": 10,
            "skip": 0,
        },
    )

    assert response.status_code == 200

    tasks = response.json()

    assert len(tasks) == 1
    assert tasks[0]["id"] == task_id
    assert tasks[0]["title"] == "Test Task"

def test_replace_task(authenticated_client, project_id, task_id):
    response = authenticated_client.put(
        f"/api/v1/tasks/{task_id}",
        params={"project_id": project_id},
        json={
            "title": "Replacement Task",
            "description": "Updated description",
            "priority": "high",
            "start_date": date.today().isoformat(),
            "due_date": (date.today() + timedelta(days=14)).isoformat(),
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == task_id
    assert data["title"] == "Replacement Task"
    assert data["description"] == "Updated description"
    assert data["priority"] == "high"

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

    # User A creates a project
    project_response = client.post(
        "/api/v1/projects/",
        headers=headers_a,
        json={"name": "User A Project"},
    )

    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    # User A creates a task
    task_response = client.post(
    "/api/v1/tasks/",
    headers=headers_a,
    params={"project_id": project_id},
    json={
        "title": "User A private task",
        "priority": "high",
        "due_date": (date.today() + timedelta(days=7)).isoformat(),
    },
    )
    assert task_response.status_code == 201
    task_id = task_response.json()["id"]

    # User B tries to read User A's task
    get_response = client.get(
        f"/api/v1/tasks/{task_id}",
        params={"project_id": project_id},
        headers=headers_b,
    )
    assert get_response.status_code == 404

    # User B tries to update User A's task
    update_response = client.patch(
        f"/api/v1/tasks/{task_id}",
        params={"project_id": project_id},
        headers=headers_b,
        json={"title": "Hacked task"},
    )
    assert update_response.status_code == 404

    # User B tries to delete User A's task
    delete_response = client.delete(
        f"/api/v1/tasks/{task_id}",
        params={"project_id": project_id},
        headers=headers_b,
    )
    assert delete_response.status_code == 404

    # Confirm User A still owns the original task
    owner_response = client.get(
        f"/api/v1/tasks/{task_id}",
        params={"project_id": project_id},
        headers=headers_a,
    )
    assert owner_response.status_code == 200
    assert owner_response.json()["title"] == "User A private task"