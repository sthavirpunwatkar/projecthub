from fastapi.testclient import TestClient

from app.main import app

from app.api.dependencies import get_task_service

class FakeTaskService:

    def get_task(self, task_id: int):
        if task_id == 1:
            return {
                "id": 1,
                "title": "Test ProjectHub",
                "description": "Testing API",
                "priority": "high",
                "start_date": "2026-12-10",
                "due_date": "2026-12-20",
                "created_at": "2026-12-10T10:00:00Z",
            }

        return None
    
client = TestClient(app)

def override_task_service():
    return FakeTaskService()

app.dependency_overrides[get_task_service] = override_task_service


def test_get_task():
    response = client.get("/api/v1/tasks/1")

    assert response.status_code == 200
    assert response.json()["title"] == "Test ProjectHub"


def test_get_missing_task():
    response = client.get("/api/v1/tasks/999")

    data = response.json()
    assert data["success"] is False
    assert data["error"]["code"] == "TASK_NOT_FOUND"
    assert data["error"]["message"] == "Task with ID 999 not found"

def test_task_not_found_error_format():
    response = client.get("/api/v1/tasks/999")

    assert response.status_code == 404

    data = response.json()
    assert data["success"] is False
    assert data["error"]["code"] == "TASK_NOT_FOUND"


def test_validation_error_format():
    response = client.post(
        "/api/v1/tasks/",
        json={
            "title": "Hi",
            "priority": "high",
            "due_date": "2026-12-25",
        },
    )

    assert response.status_code == 422

    data = response.json()
    assert data["success"] is False
    assert data["error"]["code"] == "VALIDATION_ERROR"