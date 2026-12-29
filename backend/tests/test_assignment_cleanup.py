from datetime import date, timedelta

import pytest

from app.models.project_member import ProjectMember
from app.models.task import Task
from app.repositories.project_repository import ProjectRepository


@pytest.fixture
def setup(client, user_factory):
    """Two projects; the same member has one assigned task in each."""
    owner = user_factory("owner_user")
    member = user_factory("member_user")
    projects = []

    for name in ("First", "Second"):
        project_id = client.post(
            "/api/v1/projects/",
            headers=owner["headers"],
            json={"name": name},
        ).json()["id"]

        response = client.post(
            f"/api/v1/projects/{project_id}/members",
            headers=owner["headers"],
            json={"user_id": member["id"]},
        )
        assert response.status_code == 201

        task_id = client.post(
            "/api/v1/tasks/",
            headers=owner["headers"],
            params={"project_id": project_id},
            json={
                "title": "Member's task",
                "due_date": (date.today() + timedelta(days=7)).isoformat(),
            },
        ).json()["id"]

        response = client.patch(
            f"/api/v1/tasks/{task_id}/assignee",
            headers=owner["headers"],
            params={"project_id": project_id},
            json={"user_id": member["id"]},
        )
        assert response.status_code == 200

        projects.append((project_id, task_id))

    return {"owner": owner, "member": member, "projects": projects}


def assignees(db_session, setup):
    db_session.expire_all()
    return [
        db_session.get(Task, task_id).assigned_to
        for _, task_id in setup["projects"]
    ]


def member_url(setup):
    project_id = setup["projects"][0][0]
    return f"/api/v1/projects/{project_id}/members/{setup['member']['id']}"


def test_removal_unassigns_only_that_project(client, setup, db_session):
    response = client.delete(
        member_url(setup), headers=setup["owner"]["headers"]
    )

    assert response.status_code == 204
    assert assignees(db_session, setup) == [None, setup["member"]["id"]]


@pytest.mark.parametrize(
    "role, keeps_task", [("viewer", False), ("admin", True), ("member", True)]
)
def test_role_change(client, setup, db_session, role, keeps_task):
    response = client.patch(
        member_url(setup),
        headers=setup["owner"]["headers"],
        json={"role": role},
    )

    member_id = setup["member"]["id"]
    assert response.status_code == 200
    assert assignees(db_session, setup) == [
        member_id if keeps_task else None,
        member_id,
    ]


def test_refused_removal_keeps_assignments(client, setup, db_session):
    response = client.delete(
        member_url(setup), headers=setup["member"]["headers"]
    )

    member_id = setup["member"]["id"]
    assert response.status_code == 403
    assert assignees(db_session, setup) == [member_id, member_id]


def test_failed_commit_changes_nothing(setup, db_session, monkeypatch):
    project_id = setup["projects"][0][0]
    member_id = setup["member"]["id"]
    repository = ProjectRepository(db_session)
    membership = repository.get_membership(project_id, member_id)

    def fail():
        raise RuntimeError("commit failed")

    monkeypatch.setattr(db_session, "commit", fail)

    with pytest.raises(RuntimeError):
        repository.remove_member(membership)
        repository.commit()

    db_session.rollback()

    assert assignees(db_session, setup) == [member_id, member_id]
    assert repository.get_membership(project_id, member_id) is not None
