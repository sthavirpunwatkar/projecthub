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

    assert response.status_code == 404
    assert response.json()["detail"] == "Task not Found"