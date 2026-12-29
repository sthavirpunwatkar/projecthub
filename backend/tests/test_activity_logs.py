from datetime import date

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.models.activity_log import ActivityLog
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.repositories.activity_log_repository import ActivityLogRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.activity_log import ActivityLogResponse
from app.services.activity_log_service import ActivityLogService


@pytest.fixture
def stored_log(db_session, user_factory):
    """A log for a task ID that doesn't exist, written by a non-creator."""
    owner = user_factory("log_owner")
    actor = user_factory("log_actor")
    project = ProjectRepository(db_session).create(
        {"name": "Audit"}, owner["id"]
    )

    log = ActivityLog(
        actor_id=actor["id"],
        project_id=project.id,
        resource_type="task",
        resource_id=999999,
        action="task_deleted",
        details={"before": {"title": "Gone"}, "after": None},
    )
    db_session.add(log)
    db_session.commit()

    return log


def test_log_does_not_need_its_resource_to_exist(stored_log):
    assert stored_log.created_at is not None
    assert stored_log.actor.username == "log_actor"
    assert stored_log.details == {"before": {"title": "Gone"}, "after": None}


def test_log_foreign_keys(db_session, stored_log):
    actor_id = stored_log.actor_id
    project_id = stored_log.project_id

    # An actor with history cannot be deleted
    with pytest.raises(IntegrityError):
        db_session.execute(
            text("DELETE FROM users WHERE id = :id"), {"id": actor_id}
        )
    db_session.rollback()

    # Deleting a project removes its history
    db_session.execute(
        text("DELETE FROM projects WHERE id = :id"), {"id": project_id}
    )
    db_session.commit()

    assert db_session.scalar(select(func.count(ActivityLog.id))) == 0


# --- Transaction boundary ---

def test_repository_writes_wait_for_a_commit(db_session, user_factory, audit):
    newcomer = user_factory("newcomer")["id"]
    project_id = audit["project_id"]

    TaskRepository(db_session).create(
        {
            "title": "Unsaved",
            "priority": "low",
            "start_date": date(2027, 1, 1),
            "due_date": date(2027, 1, 31),
        },
        user_id=audit["actor_id"],
        project_id=project_id,
    )
    ProjectRepository(db_session).add_member(project_id, newcomer, "member")
    db_session.rollback()

    assert db_session.scalar(select(func.count(Task.id))) == 0
    # Only the two owner memberships from the fixture remain
    assert db_session.scalar(select(func.count(ProjectMember.id))) == 2


# --- ActivityLogService ---

@pytest.fixture
def audit(db_session, user_factory):
    """The service, an actor and two of the actor's projects."""
    actor_id = user_factory("audit_actor")["id"]
    projects = ProjectRepository(db_session)

    return {
        "service": ActivityLogService(ActivityLogRepository(db_session)),
        "actor_id": actor_id,
        "project_id": projects.create({"name": "First"}, actor_id).id,
        "other_id": projects.create({"name": "Second"}, actor_id).id,
    }


def record(audit, resource_id=1, project_id=None, **values):
    audit["service"].record(
        actor_id=audit["actor_id"],
        project_id=project_id or audit["project_id"],
        resource_type="task",
        resource_id=resource_id,
        action="task_updated",
        **values,
    )


def test_record_does_not_commit(db_session, audit):
    record(audit)
    db_session.flush()
    db_session.rollback()

    assert db_session.scalar(select(func.count(ActivityLog.id))) == 0


def test_record_stores_dates_as_text(db_session, audit):
    record(audit, after={"due_date": date(2027, 1, 31)})
    db_session.commit()

    [log] = audit["service"].list_for_project(audit["project_id"])

    assert log.details == {
        "before": None,
        "after": {"due_date": "2027-01-31"},
    }


def test_listing_is_newest_first_paginated_and_scoped(db_session, audit):
    for resource_id in (1, 2, 3):
        record(audit, resource_id=resource_id)
    record(audit, resource_id=99, project_id=audit["other_id"])
    db_session.commit()

    pages = [
        [
            log.resource_id
            for log in audit["service"].list_for_project(
                audit["project_id"], skip=skip, limit=2
            )
        ]
        for skip in (0, 2, 4)
    ]

    assert pages == [[3, 2], [1], []]


def test_response_exposes_only_public_actor_fields(db_session, audit):
    record(audit)
    db_session.commit()
    [log] = audit["service"].list_for_project(audit["project_id"])

    response = ActivityLogResponse.model_validate(log).model_dump()

    assert response["actor"] == {
        "id": audit["actor_id"],
        "username": "audit_actor",
    }


# --- TaskService integration ---

@pytest.fixture
def task_ctx(client, user_factory, db_session):
    owner = user_factory("task_log_owner")
    member = user_factory("task_log_member")

    project = client.post(
        "/api/v1/projects/",
        json={"name": "Tracked"},
        headers=owner["headers"],
    ).json()
    client.post(
        f"/api/v1/projects/{project['id']}/members",
        json={"user_id": member["id"], "role": "member"},
        headers=owner["headers"],
    )

    return {
        "project_id": project["id"],
        "owner": owner,
        "member": member,
        "logs": ActivityLogService(ActivityLogRepository(db_session)),
    }


def _create_task(client, ctx, **overrides):
    payload = {
        "title": "Initial task",
        "description": "Details",
        "priority": "low",
        "start_date": "2027-01-01",
        "due_date": "2027-01-31",
        **overrides,
    }
    response = client.post(
        f"/api/v1/tasks/?project_id={ctx['project_id']}",
        json=payload,
        headers=ctx["owner"]["headers"],
    )
    assert response.status_code == 201
    return response.json()


def test_task_events_log_before_and_after_details(client, task_ctx):
    pid = task_ctx["project_id"]
    owner_h = task_ctx["owner"]["headers"]
    member_id = task_ctx["member"]["id"]

    task = _create_task(client, task_ctx)
    tid = task["id"]

    # PATCH update
    assert client.patch(
        f"/api/v1/tasks/{tid}?project_id={pid}",
        json={"title": "Renamed task"},
        headers=owner_h,
    ).status_code == 200

    # PUT replace (only priority changes)
    assert client.put(
        f"/api/v1/tasks/{tid}?project_id={pid}",
        json={
            "title": "Renamed task",
            "description": "Details",
            "priority": "high",
            "start_date": "2027-01-01",
            "due_date": "2027-01-31",
        },
        headers=owner_h,
    ).status_code == 200

    # Assign and unassign
    assert client.patch(
        f"/api/v1/tasks/{tid}/assignee?project_id={pid}",
        json={"user_id": member_id},
        headers=owner_h,
    ).status_code == 200
    assert client.patch(
        f"/api/v1/tasks/{tid}/assignee?project_id={pid}",
        json={"user_id": None},
        headers=owner_h,
    ).status_code == 200

    # Status change
    assert client.patch(
        f"/api/v1/tasks/{tid}/status?project_id={pid}",
        json={"status": "in_progress"},
        headers=owner_h,
    ).status_code == 200

    # Delete
    assert client.delete(
        f"/api/v1/tasks/{tid}?project_id={pid}",
        headers=owner_h,
    ).status_code == 204

    logs = [
        log
        for log in reversed(task_ctx["logs"].list_for_project(pid, limit=20))
        if log.resource_type == "task"
    ]

    assert [(log.action, log.resource_type, log.resource_id) for log in logs] == [
        ("task_created", "task", tid),
        ("task_updated", "task", tid),
        ("task_updated", "task", tid),
        ("task_assigned", "task", tid),
        ("task_assigned", "task", tid),
        ("task_status_changed", "task", tid),
        ("task_deleted", "task", tid),
    ]
    assert logs[0].details == {
        "before": None,
        "after": {
            "title": "Initial task",
            "description": "Details",
            "priority": "low",
            "status": "todo",
            "start_date": "2027-01-01",
            "due_date": "2027-01-31",
            "assigned_to": None,
        },
    }
    assert logs[1].details == {
        "before": {"title": "Initial task"},
        "after": {"title": "Renamed task"},
    }
    assert logs[2].details == {
        "before": {"priority": "low"},
        "after": {"priority": "high"},
    }
    assert logs[3].details == {
        "before": {"assigned_to": None},
        "after": {"assigned_to": member_id},
    }
    assert logs[4].details == {
        "before": {"assigned_to": member_id},
        "after": {"assigned_to": None},
    }
    assert logs[5].details == {
        "before": {"status": "todo"},
        "after": {"status": "in_progress"},
    }
    assert logs[6].details == {
        "before": {
            "title": "Renamed task",
            "description": "Details",
            "priority": "high",
            "status": "in_progress",
            "start_date": "2027-01-01",
            "due_date": "2027-01-31",
            "assigned_to": None,
        },
        "after": None,
    }


def test_task_no_op_and_failed_operations_do_not_log(client, task_ctx):
    pid = task_ctx["project_id"]
    owner_h = task_ctx["owner"]["headers"]
    member_id = task_ctx["member"]["id"]

    task = _create_task(client, task_ctx)
    tid = task["id"]

    # No-op PATCH, PUT, assign (already None), status (already todo)
    assert client.patch(
        f"/api/v1/tasks/{tid}?project_id={pid}",
        json={"title": "Initial task"},
        headers=owner_h,
    ).status_code == 200
    assert client.put(
        f"/api/v1/tasks/{tid}?project_id={pid}",
        json={
            "title": "Initial task",
            "description": "Details",
            "priority": "low",
            "start_date": "2027-01-01",
            "due_date": "2027-01-31",
        },
        headers=owner_h,
    ).status_code == 200
    assert client.patch(
        f"/api/v1/tasks/{tid}/assignee?project_id={pid}",
        json={"user_id": None},
        headers=owner_h,
    ).status_code == 200
    assert client.patch(
        f"/api/v1/tasks/{tid}/status?project_id={pid}",
        json={"status": "todo"},
        headers=owner_h,
    ).status_code == 200

    # Failed status transition, invalid assignee, nonexistent delete
    assert client.patch(
        f"/api/v1/tasks/{tid}/status?project_id={pid}",
        json={"status": "completed"},
        headers=owner_h,
    ).status_code == 409
    assert client.patch(
        f"/api/v1/tasks/{tid}/assignee?project_id={pid}",
        json={"user_id": 999999},
        headers=owner_h,
    ).status_code == 400
    assert client.delete(
        f"/api/v1/tasks/999999?project_id={pid}",
        headers=owner_h,
    ).status_code == 404

    # Real assign, then repeating the same assign is a no-op
    assert client.patch(
        f"/api/v1/tasks/{tid}/assignee?project_id={pid}",
        json={"user_id": member_id},
        headers=owner_h,
    ).status_code == 200
    assert client.patch(
        f"/api/v1/tasks/{tid}/assignee?project_id={pid}",
        json={"user_id": member_id},
        headers=owner_h,
    ).status_code == 200

    logs = [
        log
        for log in reversed(task_ctx["logs"].list_for_project(pid, limit=20))
        if log.resource_type == "task"
    ]
    assert [log.action for log in logs] == ["task_created", "task_assigned"]


# --- ProjectService integration ---

def test_member_events_log_before_and_after_details(client, user_factory, db_session):
    owner = user_factory("member_log_owner")
    member = user_factory("member_log_target")
    logs_service = ActivityLogService(ActivityLogRepository(db_session))

    project = client.post(
        "/api/v1/projects/",
        json={"name": "Team"},
        headers=owner["headers"],
    ).json()
    pid = project["id"]

    added = client.post(
        f"/api/v1/projects/{pid}/members",
        json={"user_id": member["id"], "role": "member"},
        headers=owner["headers"],
    )
    assert added.status_code == 201
    membership_id = added.json()["id"]

    assert client.patch(
        f"/api/v1/projects/{pid}/members/{member['id']}",
        json={"role": "viewer"},
        headers=owner["headers"],
    ).status_code == 200

    assert client.delete(
        f"/api/v1/projects/{pid}/members/{member['id']}",
        headers=owner["headers"],
    ).status_code == 204

    logs = list(reversed(logs_service.list_for_project(pid, limit=20)))

    assert [(log.action, log.resource_type, log.resource_id) for log in logs] == [
        ("member_added", "project_member", membership_id),
        ("member_role_changed", "project_member", membership_id),
        ("member_removed", "project_member", membership_id),
    ]
    assert all(log.actor_id == owner["id"] for log in logs)
    assert logs[0].details == {
        "before": None,
        "after": {"user_id": member["id"], "role": "member"},
    }
    assert logs[1].details == {
        "before": {"user_id": member["id"], "role": "member"},
        "after": {"user_id": member["id"], "role": "viewer"},
    }
    assert logs[2].details == {
        "before": {"user_id": member["id"], "role": "viewer"},
        "after": None,
    }


def test_member_no_op_and_failed_operations_do_not_log(client, user_factory, db_session):
    owner = user_factory("member_noop_owner")
    member = user_factory("member_noop_target")
    logs_service = ActivityLogService(ActivityLogRepository(db_session))

    project = client.post(
        "/api/v1/projects/",
        json={"name": "Team Guard"},
        headers=owner["headers"],
    ).json()
    pid = project["id"]

    assert client.post(
        f"/api/v1/projects/{pid}/members",
        json={"user_id": member["id"], "role": "member"},
        headers=owner["headers"],
    ).status_code == 201

    # Duplicate add, no-op role change, owner role change, unauthorized, remove owner
    assert client.post(
        f"/api/v1/projects/{pid}/members",
        json={"user_id": member["id"], "role": "member"},
        headers=owner["headers"],
    ).status_code == 409
    assert client.patch(
        f"/api/v1/projects/{pid}/members/{member['id']}",
        json={"role": "member"},
        headers=owner["headers"],
    ).status_code == 200
    assert client.patch(
        f"/api/v1/projects/{pid}/members/{owner['id']}",
        json={"role": "admin"},
        headers=owner["headers"],
    ).status_code == 400
    assert client.patch(
        f"/api/v1/projects/{pid}/members/{member['id']}",
        json={"role": "admin"},
        headers=member["headers"],
    ).status_code == 403
    assert client.delete(
        f"/api/v1/projects/{pid}/members/{owner['id']}",
        headers=owner["headers"],
    ).status_code == 400

    logs = list(reversed(logs_service.list_for_project(pid, limit=20)))
    assert [log.action for log in logs] == ["member_added"]


# --- Activities endpoint ---

def test_get_project_activities_ordering_pagination_and_actor(client, user_factory):
    owner = user_factory("act_api_owner")
    viewer = user_factory("act_api_viewer")

    project_id = client.post(
        "/api/v1/projects/",
        json={"name": "Feed"},
        headers=owner["headers"],
    ).json()["id"]
    other_project_id = client.post(
        "/api/v1/projects/",
        json={"name": "Other"},
        headers=owner["headers"],
    ).json()["id"]

    # Action 1: add viewer
    assert client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"user_id": viewer["id"], "role": "viewer"},
        headers=owner["headers"],
    ).status_code == 201

    # Action 2 & 3: create and delete task in this project
    task_id = client.post(
        f"/api/v1/tasks/?project_id={project_id}",
        json={"title": "Temp task", "due_date": "2027-01-31"},
        headers=owner["headers"],
    ).json()["id"]
    assert client.delete(
        f"/api/v1/tasks/{task_id}?project_id={project_id}",
        headers=owner["headers"],
    ).status_code == 204

    # Noise in another project must not leak into this feed
    assert client.post(
        f"/api/v1/tasks/?project_id={other_project_id}",
        json={"title": "Other task", "due_date": "2027-01-31"},
        headers=owner["headers"],
    ).status_code == 201

    # Viewer can read history, newest first, paginated
    page1 = client.get(
        f"/api/v1/projects/{project_id}/activities?skip=0&limit=2",
        headers=viewer["headers"],
    )
    page2 = client.get(
        f"/api/v1/projects/{project_id}/activities?skip=2&limit=2",
        headers=viewer["headers"],
    )
    assert page1.status_code == 200
    assert page2.status_code == 200

    items1 = page1.json()
    items2 = page2.json()
    assert [item["action"] for item in items1] == ["task_deleted", "task_created"]
    assert [item["action"] for item in items2] == ["member_added"]
    assert items1[0]["actor"] == {"id": owner["id"], "username": "act_api_owner"}
    assert "email" not in items1[0]["actor"]
    assert "hashed_password" not in items1[0]["actor"]
    assert items1[0]["resource_id"] == task_id
    assert items1[0]["details"]["after"] is None


def test_get_project_activities_auth_and_validation(client, user_factory):
    owner = user_factory("act_auth_owner")
    outsider = user_factory("act_auth_outsider")

    project_id = client.post(
        "/api/v1/projects/",
        json={"name": "Private"},
        headers=owner["headers"],
    ).json()["id"]

    # Unauthenticated
    assert client.get(f"/api/v1/projects/{project_id}/activities").status_code == 401

    # Non-member & nonexistent project
    assert client.get(
        f"/api/v1/projects/{project_id}/activities",
        headers=outsider["headers"],
    ).status_code == 404
    assert client.get(
        "/api/v1/projects/999999/activities",
        headers=owner["headers"],
    ).status_code == 404

    # Invalid pagination and overflowing project_id
    assert client.get(
        f"/api/v1/projects/{project_id}/activities?skip=-1",
        headers=owner["headers"],
    ).status_code == 422
    assert client.get(
        f"/api/v1/projects/{project_id}/activities?limit=0",
        headers=owner["headers"],
    ).status_code == 422
    assert client.get(
        f"/api/v1/projects/{project_id}/activities?limit=101",
        headers=owner["headers"],
    ).status_code == 422
    assert client.get(
        "/api/v1/projects/9999999999/activities",
        headers=owner["headers"],
    ).status_code == 422
