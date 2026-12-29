import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.models.notification import Notification
from app.repositories.notification_repository import NotificationRepository
from app.repositories.project_repository import ProjectRepository


@pytest.fixture
def seed_users_and_project(client, user_factory):
    owner = user_factory("notif_owner")
    member = user_factory("notif_member")
    project_id = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Notif Project"},
    ).json()["id"]
    return {"owner": owner, "member": member, "project_id": project_id}


def _make_notification(**overrides) -> Notification:
    data = {
        "resource_type": "task",
        "resource_id": 999999,
        "notification_type": "task_assigned",
        "title": "Task assigned",
        "message": "You were assigned to task 'Alpha'.",
        **overrides,
    }
    return Notification(**data)


def test_notification_rejects_invalid_type_and_resource_type(
    db_session, seed_users_and_project
):
    s = seed_users_and_project

    for field, value in (
        ("notification_type", "unknown_event"),
        ("resource_type", "unknown_resource"),
    ):
        db_session.add(
            _make_notification(
                recipient_id=s["member"]["id"],
                actor_id=s["owner"]["id"],
                project_id=s["project_id"],
                **{field: value},
            )
        )
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()


def test_notification_foreign_keys_and_non_fk_resource(
    db_session, seed_users_and_project
):
    s = seed_users_and_project
    notif = _make_notification(
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
    )
    db_session.add(notif)
    db_session.commit()

    assert notif.created_at is not None
    assert notif.is_read is False
    assert notif.actor.username == "notif_owner"

    # Actor with notifications cannot be deleted
    with pytest.raises(IntegrityError):
        db_session.execute(
            text("DELETE FROM users WHERE id = :id"), {"id": s["owner"]["id"]}
        )
    db_session.rollback()

    # Deleting recipient cascades their notifications
    db_session.execute(
        text("DELETE FROM users WHERE id = :id"), {"id": s["member"]["id"]}
    )
    db_session.commit()
    assert db_session.scalar(select(func.count(Notification.id))) == 0

    # Deleting project cascades its notifications
    other_project = ProjectRepository(db_session).create(
        {"name": "Gone"}, s["owner"]["id"]
    )
    db_session.add(
        _make_notification(
            recipient_id=s["owner"]["id"],
            actor_id=s["owner"]["id"],
            project_id=other_project.id,
        )
    )
    db_session.commit()
    db_session.execute(
        text("DELETE FROM projects WHERE id = :id"), {"id": other_project.id}
    )
    db_session.commit()
    assert db_session.scalar(select(func.count(Notification.id))) == 0


def test_add_many_does_not_commit(db_session, seed_users_and_project):
    s = seed_users_and_project
    repo = NotificationRepository(db_session)
    repo.add_many(
        [
            _make_notification(
                recipient_id=s["member"]["id"],
                actor_id=s["owner"]["id"],
                project_id=s["project_id"],
            )
        ]
    )
    db_session.rollback()

    assert db_session.scalar(select(func.count(Notification.id))) == 0


# --- API endpoints ---

def _create_stored_notification(db_session, *, recipient_id, actor_id, project_id, **overrides):
    notif = _make_notification(
        recipient_id=recipient_id,
        actor_id=actor_id,
        project_id=project_id,
        **overrides,
    )
    db_session.add(notif)
    db_session.commit()
    db_session.refresh(notif)
    return notif


def test_notifications_require_authentication(client):
    assert client.get("/api/v1/notifications").status_code == 401
    assert client.get("/api/v1/notifications/unread-count").status_code == 401
    assert client.patch("/api/v1/notifications/read-all").status_code == 401
    assert client.get("/api/v1/notifications/1").status_code == 401
    assert client.patch("/api/v1/notifications/1/read").status_code == 401
    assert client.delete("/api/v1/notifications/1").status_code == 401


def test_list_notifications_scoped_ordered_filtered_and_paginated(
    client, db_session, seed_users_and_project
):
    s = seed_users_and_project
    n1 = _create_stored_notification(
        db_session,
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
        title="First",
    )
    n2 = _create_stored_notification(
        db_session,
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
        title="Second",
    )
    n3 = _create_stored_notification(
        db_session,
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
        title="Third",
    )
    # Belongs to another user — must never appear
    _create_stored_notification(
        db_session,
        recipient_id=s["owner"]["id"],
        actor_id=s["member"]["id"],
        project_id=s["project_id"],
        title="Owner only",
    )

    headers = s["member"]["headers"]

    # Mark middle notification read
    assert client.patch(
        f"/api/v1/notifications/{n2.id}/read", headers=headers
    ).status_code == 200

    page1 = client.get(
        "/api/v1/notifications", params={"skip": 0, "limit": 2}, headers=headers
    )
    page2 = client.get(
        "/api/v1/notifications", params={"skip": 2, "limit": 2}, headers=headers
    )
    unread = client.get(
        "/api/v1/notifications", params={"unread_only": True}, headers=headers
    )

    assert page1.status_code == 200
    assert [item["id"] for item in page1.json()] == [n3.id, n2.id]
    assert [item["id"] for item in page2.json()] == [n1.id]
    assert [item["id"] for item in unread.json()] == [n3.id, n1.id]

    first_item = page1.json()[0]
    assert first_item["actor"] == {"id": s["owner"]["id"], "username": "notif_owner"}
    assert "email" not in first_item["actor"]
    assert "hashed_password" not in first_item["actor"]

    for params in ({"skip": -1}, {"limit": 0}, {"limit": 101}):
        assert (
            client.get(
                "/api/v1/notifications", params=params, headers=headers
            ).status_code
            == 422
        )


def test_unread_count_is_scoped_and_updates(
    client, db_session, seed_users_and_project
):
    s = seed_users_and_project
    n1 = _create_stored_notification(
        db_session,
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
    )
    _create_stored_notification(
        db_session,
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
    )
    _create_stored_notification(
        db_session,
        recipient_id=s["owner"]["id"],
        actor_id=s["member"]["id"],
        project_id=s["project_id"],
    )

    assert (
        client.get(
            "/api/v1/notifications/unread-count", headers=s["member"]["headers"]
        ).json()
        == {"unread_count": 2}
    )
    assert (
        client.get(
            "/api/v1/notifications/unread-count", headers=s["owner"]["headers"]
        ).json()
        == {"unread_count": 1}
    )

    client.patch(
        f"/api/v1/notifications/{n1.id}/read", headers=s["member"]["headers"]
    )
    assert (
        client.get(
            "/api/v1/notifications/unread-count", headers=s["member"]["headers"]
        ).json()
        == {"unread_count": 1}
    )


def test_get_read_and_delete_hide_other_users_notifications(
    client, db_session, seed_users_and_project
):
    s = seed_users_and_project
    notif = _create_stored_notification(
        db_session,
        recipient_id=s["owner"]["id"],
        actor_id=s["member"]["id"],
        project_id=s["project_id"],
    )
    other_headers = s["member"]["headers"]

    for target_id in (notif.id, 999999):
        for resp in (
            client.get(f"/api/v1/notifications/{target_id}", headers=other_headers),
            client.patch(
                f"/api/v1/notifications/{target_id}/read", headers=other_headers
            ),
            client.delete(
                f"/api/v1/notifications/{target_id}", headers=other_headers
            ),
        ):
            assert resp.status_code == 404
            assert resp.json()["error"]["code"] == "NOTIFICATION_NOT_FOUND"

    # Owner's notification is untouched
    owner_get = client.get(
        f"/api/v1/notifications/{notif.id}", headers=s["owner"]["headers"]
    )
    assert owner_get.status_code == 200
    assert owner_get.json()["is_read"] is False
    assert owner_get.json()["read_at"] is None

    for bad_id in (0, "abc", 99999999999):
        assert (
            client.get(
                f"/api/v1/notifications/{bad_id}", headers=other_headers
            ).status_code
            == 422
        )
        assert (
            client.patch(
                f"/api/v1/notifications/{bad_id}/read", headers=other_headers
            ).status_code
            == 422
        )
        assert (
            client.delete(
                f"/api/v1/notifications/{bad_id}", headers=other_headers
            ).status_code
            == 422
        )


def test_mark_read_is_idempotent(client, db_session, seed_users_and_project):
    s = seed_users_and_project
    notif = _create_stored_notification(
        db_session,
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
    )
    headers = s["member"]["headers"]

    first = client.patch(f"/api/v1/notifications/{notif.id}/read", headers=headers)
    second = client.patch(f"/api/v1/notifications/{notif.id}/read", headers=headers)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["is_read"] is True
    assert first.json()["read_at"] is not None
    assert second.json()["read_at"] == first.json()["read_at"]


def test_mark_all_read_is_scoped_and_reports_count(
    client, db_session, seed_users_and_project
):
    s = seed_users_and_project
    already_read = _create_stored_notification(
        db_session,
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
    )
    for _ in range(2):
        _create_stored_notification(
            db_session,
            recipient_id=s["member"]["id"],
            actor_id=s["owner"]["id"],
            project_id=s["project_id"],
        )
    _create_stored_notification(
        db_session,
        recipient_id=s["owner"]["id"],
        actor_id=s["member"]["id"],
        project_id=s["project_id"],
    )

    original_read_at = client.patch(
        f"/api/v1/notifications/{already_read.id}/read",
        headers=s["member"]["headers"],
    ).json()["read_at"]

    first = client.patch(
        "/api/v1/notifications/read-all", headers=s["member"]["headers"]
    )
    second = client.patch(
        "/api/v1/notifications/read-all", headers=s["member"]["headers"]
    )

    assert first.status_code == 200
    assert first.json() == {"updated": 2}
    assert second.status_code == 200
    assert second.json() == {"updated": 0}
    assert (
        client.get(
            f"/api/v1/notifications/{already_read.id}",
            headers=s["member"]["headers"],
        ).json()["read_at"]
        == original_read_at
    )
    assert (
        client.get(
            "/api/v1/notifications/unread-count", headers=s["owner"]["headers"]
        ).json()
        == {"unread_count": 1}
    )


def test_delete_notification(client, db_session, seed_users_and_project):
    s = seed_users_and_project
    notif = _create_stored_notification(
        db_session,
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
    )
    headers = s["member"]["headers"]

    deleted = client.delete(f"/api/v1/notifications/{notif.id}", headers=headers)
    assert deleted.status_code == 204
    assert client.get("/api/v1/notifications", headers=headers).json() == []
    repeat = client.delete(f"/api/v1/notifications/{notif.id}", headers=headers)
    assert repeat.status_code == 404
    assert repeat.json()["error"]["code"] == "NOTIFICATION_NOT_FOUND"


# --- Shared team fixture for workflow integration tests ---

@pytest.fixture
def team(client, user_factory):
    names = ("owner", "member1", "member2", "viewer", "outsider")
    users = {name: user_factory(f"n_{name}") for name in names}
    owner_h = users["owner"]["headers"]

    project_id = client.post(
        "/api/v1/projects/",
        headers=owner_h,
        json={"name": "Workflow"},
    ).json()["id"]

    for name, role in (
        ("member1", "member"),
        ("member2", "member"),
        ("viewer", "viewer"),
    ):
        assert (
            client.post(
                f"/api/v1/projects/{project_id}/members",
                headers=owner_h,
                json={"user_id": users[name]["id"], "role": role},
            ).status_code
            == 201
        )

    return {**users, "project_id": project_id}


def _create_task(client, team, actor="owner", title="Ship API"):
    response = client.post(
        "/api/v1/tasks/",
        params={"project_id": team["project_id"]},
        headers=team[actor]["headers"],
        json={"title": title, "due_date": "2027-01-31"},
    )
    assert response.status_code == 201
    return response.json()


def _notifications_for(client, user, **params):
    response = client.get(
        "/api/v1/notifications", headers=user["headers"], params=params
    )
    assert response.status_code == 200
    return response.json()


def _clear_notifications(db_session):
    db_session.execute(text("DELETE FROM notifications"))
    db_session.commit()


# --- Task assignment & status notifications ---

def test_task_assignment_notifications(client, db_session, team):
    pid = team["project_id"]
    task = _create_task(client, team)
    tid = task["id"]
    _clear_notifications(db_session)

    # Assign None -> member1
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/assignee",
            params={"project_id": pid},
            headers=team["owner"]["headers"],
            json={"user_id": team["member1"]["id"]},
        ).status_code
        == 200
    )
    m1 = _notifications_for(client, team["member1"])
    assert len(m1) == 1
    assert m1[0]["notification_type"] == "task_assigned"
    assert m1[0]["resource_type"] == "task"
    assert m1[0]["resource_id"] == tid
    assert m1[0]["actor"]["id"] == team["owner"]["id"]
    assert m1[0]["message"] == "You were assigned to task 'Ship API'."

    # Reassign member1 -> member2
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/assignee",
            params={"project_id": pid},
            headers=team["owner"]["headers"],
            json={"user_id": team["member2"]["id"]},
        ).status_code
        == 200
    )
    assert [
        n["notification_type"] for n in _notifications_for(client, team["member1"])
    ] == ["task_unassigned", "task_assigned"]
    assert [
        n["notification_type"] for n in _notifications_for(client, team["member2"])
    ] == ["task_assigned"]

    # Repeat no-op: no new notifications
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/assignee",
            params={"project_id": pid},
            headers=team["owner"]["headers"],
            json={"user_id": team["member2"]["id"]},
        ).status_code
        == 200
    )
    assert len(_notifications_for(client, team["member2"])) == 1

    # Unassign member2 -> None
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/assignee",
            params={"project_id": pid},
            headers=team["owner"]["headers"],
            json={"user_id": None},
        ).status_code
        == 200
    )
    assert [
        n["notification_type"] for n in _notifications_for(client, team["member2"])
    ] == ["task_unassigned", "task_assigned"]

    # Self-assign and self-unassign do not notify actor
    _clear_notifications(db_session)
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/assignee",
            params={"project_id": pid},
            headers=team["member1"]["headers"],
            json={"user_id": team["member1"]["id"]},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/assignee",
            params={"project_id": pid},
            headers=team["member1"]["headers"],
            json={"user_id": None},
        ).status_code
        == 200
    )
    assert _notifications_for(client, team["member1"]) == []

    # Invalid assignment (viewer / outsider) creates no notifications
    for bad_uid in (team["viewer"]["id"], team["outsider"]["id"]):
        assert (
            client.patch(
                f"/api/v1/tasks/{tid}/assignee",
                params={"project_id": pid},
                headers=team["owner"]["headers"],
                json={"user_id": bad_uid},
            ).status_code
            == 400
        )
    assert db_session.scalar(select(func.count(Notification.id))) == 0


def test_task_status_notifications(client, db_session, team):
    pid = team["project_id"]
    task = _create_task(client, team, actor="owner", title="Deploy")
    tid = task["id"]

    # Owner assigns to member1, member2 moves status -> notifies owner + member1
    client.patch(
        f"/api/v1/tasks/{tid}/assignee",
        params={"project_id": pid},
        headers=team["owner"]["headers"],
        json={"user_id": team["member1"]["id"]},
    )
    _clear_notifications(db_session)

    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/status",
            params={"project_id": pid},
            headers=team["member2"]["headers"],
            json={"status": "in_progress"},
        ).status_code
        == 200
    )
    assert len(_notifications_for(client, team["owner"])) == 1
    assert len(_notifications_for(client, team["member1"])) == 1
    assert _notifications_for(client, team["member2"]) == []
    assert (
        _notifications_for(client, team["owner"])[0]["message"]
        == "Task 'Deploy' moved from 'todo' to 'in_progress'."
    )

    # No-op repeat and invalid transition emit 0
    _clear_notifications(db_session)
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/status",
            params={"project_id": pid},
            headers=team["member2"]["headers"],
            json={"status": "in_progress"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/status",
            params={"project_id": pid},
            headers=team["member2"]["headers"],
            json={"status": "completed"},
        ).status_code
        == 409
    )
    assert db_session.scalar(select(func.count(Notification.id))) == 0

    # Deduplicate when owner == assignee
    client.patch(
        f"/api/v1/tasks/{tid}/assignee",
        params={"project_id": pid},
        headers=team["owner"]["headers"],
        json={"user_id": team["owner"]["id"]},
    )
    _clear_notifications(db_session)
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/status",
            params={"project_id": pid},
            headers=team["member2"]["headers"],
            json={"status": "in_review"},
        ).status_code
        == 200
    )
    assert len(_notifications_for(client, team["owner"])) == 1

    # Removed former task owner receives no subsequent status notification
    owned_by_m1 = _create_task(client, team, actor="member1", title="Secret")
    assert (
        client.delete(
            f"/api/v1/projects/{pid}/members/{team['member1']['id']}",
            headers=team["owner"]["headers"],
        ).status_code
        == 204
    )
    _clear_notifications(db_session)
    assert (
        client.patch(
            f"/api/v1/tasks/{owned_by_m1['id']}/status",
            params={"project_id": pid},
            headers=team["owner"]["headers"],
            json={"status": "in_progress"},
        ).status_code
        == 200
    )
    assert db_session.scalar(select(func.count(Notification.id))) == 0


def test_task_notification_rolls_back_on_commit_failure(
    client, db_session, team, monkeypatch
):
    from app.repositories.task_repository import TaskRepository

    task = _create_task(client, team)
    tid = task["id"]
    _clear_notifications(db_session)

    def boom(self):
        raise RuntimeError("boom")

    monkeypatch.setattr(TaskRepository, "commit", boom)

    with pytest.raises(RuntimeError, match="boom"):
        client.patch(
            f"/api/v1/tasks/{tid}/assignee",
            params={"project_id": team["project_id"]},
            headers=team["owner"]["headers"],
            json={"user_id": team["member1"]["id"]},
        )
    db_session.rollback()

    fetched = client.get(
        f"/api/v1/tasks/{tid}",
        params={"project_id": team["project_id"]},
        headers=team["owner"]["headers"],
    ).json()
    assert fetched["assigned_to"] is None
    assert db_session.scalar(select(func.count(Notification.id))) == 0


# --- Comment notifications ---

def _comments_url(project_id, task_id):
    return f"/api/v1/projects/{project_id}/tasks/{task_id}/comments"


def test_comment_notifications(client, db_session, team):
    pid = team["project_id"]
    task = _create_task(client, team, actor="owner", title="Review PR")
    tid = task["id"]

    client.patch(
        f"/api/v1/tasks/{tid}/assignee",
        params={"project_id": pid},
        headers=team["owner"]["headers"],
        json={"user_id": team["member1"]["id"]},
    )
    _clear_notifications(db_session)

    created = client.post(
        _comments_url(pid, tid),
        headers=team["member2"]["headers"],
        json={"content": "Secret body text"},
    )
    assert created.status_code == 201
    comment_id = created.json()["id"]

    for recipient in (team["owner"], team["member1"]):
        items = _notifications_for(client, recipient)
        assert len(items) == 1
        assert items[0]["notification_type"] == "comment_added"
        assert items[0]["resource_type"] == "comment"
        assert items[0]["resource_id"] == comment_id
        assert items[0]["actor"]["id"] == team["member2"]["id"]
        assert items[0]["message"] == "New comment on task 'Review PR'."
        assert "Secret body text" not in items[0]["message"]
    assert _notifications_for(client, team["member2"]) == []

    # Deduplicate when owner == assignee
    client.patch(
        f"/api/v1/tasks/{tid}/assignee",
        params={"project_id": pid},
        headers=team["owner"]["headers"],
        json={"user_id": team["owner"]["id"]},
    )
    _clear_notifications(db_session)
    assert (
        client.post(
            _comments_url(pid, tid),
            headers=team["member1"]["headers"],
            json={"content": "Again"},
        ).status_code
        == 201
    )
    assert len(_notifications_for(client, team["owner"])) == 1


def test_comment_skips_removed_former_task_owner(client, db_session, team):
    pid = team["project_id"]
    task = _create_task(client, team, actor="member1", title="Private task")
    assert (
        client.delete(
            f"/api/v1/projects/{pid}/members/{team['member1']['id']}",
            headers=team["owner"]["headers"],
        ).status_code
        == 204
    )
    _clear_notifications(db_session)

    assert (
        client.post(
            _comments_url(pid, task["id"]),
            headers=team["owner"]["headers"],
            json={"content": "Post-removal comment"},
        ).status_code
        == 201
    )
    assert db_session.scalar(select(func.count(Notification.id))) == 0


def test_failed_comment_creates_no_notification(client, db_session, team):
    pid = team["project_id"]
    task = _create_task(client, team)
    _clear_notifications(db_session)

    assert (
        client.post(
            _comments_url(pid, task["id"]),
            headers=team["viewer"]["headers"],
            json={"content": "Nope"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            _comments_url(pid, task["id"]),
            headers=team["outsider"]["headers"],
            json={"content": "Nope"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            _comments_url(pid, task["id"]),
            headers=team["member1"]["headers"],
            json={"content": "   "},
        ).status_code
        == 422
    )
    assert db_session.scalar(select(func.count(Notification.id))) == 0


def test_comment_notification_rolls_back_on_commit_failure(
    client, db_session, team, monkeypatch
):
    from app.models.comment import Comment
    from app.repositories.comment_repository import CommentRepository

    pid = team["project_id"]
    task = _create_task(client, team)
    _clear_notifications(db_session)

    def boom(self):
        raise RuntimeError("boom")

    monkeypatch.setattr(CommentRepository, "commit", boom)

    with pytest.raises(RuntimeError, match="boom"):
        client.post(
            _comments_url(pid, task["id"]),
            headers=team["member1"]["headers"],
            json={"content": "Unsaved"},
        )
    db_session.rollback()

    assert db_session.scalar(select(func.count(Comment.id))) == 0
    assert db_session.scalar(select(func.count(Notification.id))) == 0


def test_deleting_comment_or_task_preserves_notification(client, db_session, team):
    pid = team["project_id"]
    task = _create_task(client, team, actor="owner", title="Ephemeral")
    tid = task["id"]
    _clear_notifications(db_session)

    comment_id = client.post(
        _comments_url(pid, tid),
        headers=team["member1"]["headers"],
        json={"content": "Temp"},
    ).json()["id"]

    # Deleting the comment leaves the notification readable
    assert (
        client.delete(
            f"{_comments_url(pid, tid)}/{comment_id}",
            headers=team["member1"]["headers"],
        ).status_code
        == 204
    )
    assert len(_notifications_for(client, team["owner"])) == 1

    # Deleting the task leaves the notification readable
    assert (
        client.delete(
            f"/api/v1/tasks/{tid}",
            params={"project_id": pid},
            headers=team["owner"]["headers"],
        ).status_code
        == 204
    )
    assert len(_notifications_for(client, team["owner"])) == 1

    # Deleting the project cascades its notifications
    db_session.execute(text("DELETE FROM projects WHERE id = :id"), {"id": pid})
    db_session.commit()
    assert db_session.scalar(select(func.count(Notification.id))) == 0


# --- Project membership notifications ---

def test_member_lifecycle_notifications(client, db_session, team):
    pid = team["project_id"]
    target = team["outsider"]

    added = client.post(
        f"/api/v1/projects/{pid}/members",
        headers=team["owner"]["headers"],
        json={"user_id": target["id"], "role": "member"},
    )
    assert added.status_code == 201
    membership_id = added.json()["id"]

    # Assign a task so we also verify viewer demotion does not spam task_unassigned
    task = _create_task(client, team, title="Assigned task")
    assert (
        client.patch(
            f"/api/v1/tasks/{task['id']}/assignee",
            params={"project_id": pid},
            headers=team["owner"]["headers"],
            json={"user_id": target["id"]},
        ).status_code
        == 200
    )

    assert (
        client.patch(
            f"/api/v1/projects/{pid}/members/{target['id']}",
            headers=team["owner"]["headers"],
            json={"role": "viewer"},
        ).status_code
        == 200
    )

    assert (
        client.delete(
            f"/api/v1/projects/{pid}/members/{target['id']}",
            headers=team["owner"]["headers"],
        ).status_code
        == 204
    )

    items = _notifications_for(client, target)
    assert [n["notification_type"] for n in items] == [
        "member_removed",
        "member_role_changed",
        "task_assigned",
        "member_added",
    ]
    assert items[0]["resource_type"] == "project_member"
    assert items[0]["resource_id"] == membership_id
    assert items[0]["message"] == "You were removed from project 'Workflow'."
    assert (
        items[1]["message"]
        == "Your role in project 'Workflow' changed from member to viewer."
    )
    assert items[3]["message"] == "You were added to project 'Workflow' as member."


def test_member_noop_and_failed_ops_do_not_notify(client, db_session, team):
    pid = team["project_id"]
    _clear_notifications(db_session)

    # Duplicate add 409, same-role PATCH 200, unauthorized 403, owner changes 400
    assert (
        client.post(
            f"/api/v1/projects/{pid}/members",
            headers=team["owner"]["headers"],
            json={"user_id": team["member1"]["id"], "role": "member"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/projects/{pid}/members/{team['member1']['id']}",
            headers=team["owner"]["headers"],
            json={"role": "member"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/projects/{pid}/members/{team['member1']['id']}",
            headers=team["member1"]["headers"],
            json={"role": "admin"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/projects/{pid}/members/{team['owner']['id']}",
            headers=team["owner"]["headers"],
            json={"role": "admin"},
        ).status_code
        == 400
    )
    assert (
        client.delete(
            f"/api/v1/projects/{pid}/members/{team['owner']['id']}",
            headers=team["owner"]["headers"],
        ).status_code
        == 400
    )
    assert db_session.scalar(select(func.count(Notification.id))) == 0


def test_member_notification_rolls_back_on_commit_failure(
    client, db_session, team, monkeypatch
):
    from app.models.project_member import ProjectMember

    pid = team["project_id"]
    target = team["outsider"]
    _clear_notifications(db_session)

    def boom(self):
        raise RuntimeError("boom")

    monkeypatch.setattr(ProjectRepository, "commit", boom)

    with pytest.raises(RuntimeError, match="boom"):
        client.post(
            f"/api/v1/projects/{pid}/members",
            headers=team["owner"]["headers"],
            json={"user_id": target["id"], "role": "member"},
        )
    db_session.rollback()

    membership = db_session.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == pid,
            ProjectMember.user_id == target["id"],
        )
    )
    assert membership is None
    assert db_session.scalar(select(func.count(Notification.id))) == 0


# --- Additional actor/RBAC & concurrency coverage ---

def test_task_status_actor_and_rbac_cases(client, db_session, team):
    pid = team["project_id"]
    task = _create_task(client, team, actor="owner", title="Track")
    tid = task["id"]

    client.patch(
        f"/api/v1/tasks/{tid}/assignee",
        params={"project_id": pid},
        headers=team["owner"]["headers"],
        json={"user_id": team["member1"]["id"]},
    )
    _clear_notifications(db_session)

    # Owner moves status -> notifies only assignee
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/status",
            params={"project_id": pid},
            headers=team["owner"]["headers"],
            json={"status": "in_progress"},
        ).status_code
        == 200
    )
    assert _notifications_for(client, team["owner"]) == []
    assert len(_notifications_for(client, team["member1"])) == 1

    # Assignee moves status -> notifies only owner
    _clear_notifications(db_session)
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/status",
            params={"project_id": pid},
            headers=team["member1"]["headers"],
            json={"status": "in_review"},
        ).status_code
        == 200
    )
    assert len(_notifications_for(client, team["owner"])) == 1
    assert _notifications_for(client, team["member1"]) == []

    # Viewer 403 and outsider 404 emit no notifications
    _clear_notifications(db_session)
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/status",
            params={"project_id": pid},
            headers=team["viewer"]["headers"],
            json={"status": "completed"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/status",
            params={"project_id": pid},
            headers=team["outsider"]["headers"],
            json={"status": "completed"},
        ).status_code
        == 404
    )
    assert db_session.scalar(select(func.count(Notification.id))) == 0


def test_concurrent_assign_task_no_duplicates(client, db_session, team):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from app.api.dependencies import get_task_service
    from app.core.database import SessionLocal

    pid = team["project_id"]
    task = _create_task(client, team, actor="owner", title="Race assign")
    tid = task["id"]
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/assignee",
            params={"project_id": pid},
            headers=team["owner"]["headers"],
            json={"user_id": team["member1"]["id"]},
        ).status_code
        == 200
    )
    _clear_notifications(db_session)
    # Release any snapshot locks before worker threads run
    db_session.commit()

    barrier = Barrier(2)

    def reassign():
        session = SessionLocal()
        try:
            service = get_task_service(session)
            barrier.wait(timeout=5)
            service.assign_task(
                tid, pid, team["owner"]["id"], team["member2"]["id"]
            )
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(reassign), pool.submit(reassign)]
        for fut in futures:
            fut.result()

    assert [
        n["notification_type"] for n in _notifications_for(client, team["member1"])
    ] == ["task_unassigned"]
    assert [
        n["notification_type"] for n in _notifications_for(client, team["member2"])
    ] == ["task_assigned"]


def test_concurrent_mark_read_and_delete(db_session, seed_users_and_project):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from app.core.database import SessionLocal
    from app.services.notification_service import NotificationService

    s = seed_users_and_project
    n_read = _create_stored_notification(
        db_session,
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
    )
    n_del = _create_stored_notification(
        db_session,
        recipient_id=s["member"]["id"],
        actor_id=s["owner"]["id"],
        project_id=s["project_id"],
    )

    read_barrier = Barrier(2)

    def mark():
        session = SessionLocal()
        try:
            service = NotificationService(NotificationRepository(session))
            read_barrier.wait(timeout=5)
            return service.mark_as_read(n_read.id, s["member"]["id"]).read_at
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1, r2 = [f.result() for f in (pool.submit(mark), pool.submit(mark))]

    assert r1 is not None
    assert r1 == r2

    del_barrier = Barrier(2)

    def remove():
        session = SessionLocal()
        try:
            service = NotificationService(NotificationRepository(session))
            del_barrier.wait(timeout=5)
            return service.delete_notification(n_del.id, s["member"]["id"])
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [f.result() for f in (pool.submit(remove), pool.submit(remove))]

    assert sorted(results) == [False, True]


@pytest.mark.parametrize("action", ["remove", "demote"])
@pytest.mark.parametrize("self_assign", [False, True])
def test_assign_after_concurrent_member_change_is_rejected(
    client, db_session, team, action, self_assign
):
    from concurrent.futures import ThreadPoolExecutor, wait
    from threading import Event
    from app.api.dependencies import get_project_service, get_task_service
    from app.core.database import SessionLocal
    from app.models.task import Task

    pid = team["project_id"]
    target_id = team["member1"]["id"]
    actor_id = target_id if self_assign else team["owner"]["id"]
    task = _create_task(client, team, actor="owner", title="Race member change")
    tid = task["id"]
    _clear_notifications(db_session)
    db_session.commit()

    lock_held = Event()
    allow_commit = Event()

    def mutate_member():
        session = SessionLocal()
        try:
            service = get_project_service(session)
            original_unassign = service.repository._unassign_tasks

            def paused_unassign(project_id, user_id):
                original_unassign(project_id, user_id)
                lock_held.set()
                assert allow_commit.wait(timeout=5)

            service.repository._unassign_tasks = paused_unassign
            if action == "remove":
                service.remove_project_member(pid, team["owner"]["id"], target_id)
            else:
                service.update_project_member_role(
                    pid, team["owner"]["id"], target_id, "viewer"
                )
        finally:
            session.close()

    def assign():
        session = SessionLocal()
        try:
            service = get_task_service(session)
            service.assign_task(tid, pid, actor_id, target_id)
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_mutate = pool.submit(mutate_member)
        try:
            assert lock_held.wait(timeout=5)
            f_assign = pool.submit(assign)
            done, _ = wait({f_assign}, timeout=0.2)
            assert not done
        finally:
            allow_commit.set()

        f_mutate.result(timeout=5)
        with pytest.raises(
            ValueError, match="User cannot be assigned to tasks in this project"
        ):
            f_assign.result(timeout=5)

    db_session.expire_all()
    assert db_session.get(Task, tid).assigned_to is None
    assert [
        n["notification_type"]
        for n in _notifications_for(client, team["member1"])
    ] == ["member_removed" if action == "remove" else "member_role_changed"]


@pytest.mark.parametrize("action", ["remove", "demote"])
def test_member_change_waits_for_inflight_assign_and_unassigns_task(
    client, db_session, team, action
):
    from concurrent.futures import ThreadPoolExecutor, wait
    from threading import Event
    from app.api.dependencies import get_project_service, get_task_service
    from app.core.database import SessionLocal
    from app.models.task import Task

    pid = team["project_id"]
    target_id = team["member1"]["id"]
    task = _create_task(client, team, actor="owner", title="Assign wins race")
    tid = task["id"]
    _clear_notifications(db_session)
    db_session.commit()

    assign_locked = Event()
    allow_assign_commit = Event()

    def assign():
        session = SessionLocal()
        try:
            service = get_task_service(session)
            original_set = service.repository.set_assignee

            def paused_set(task_obj, user_id):
                result = original_set(task_obj, user_id)
                assign_locked.set()
                assert allow_assign_commit.wait(timeout=5)
                return result

            service.repository.set_assignee = paused_set
            service.assign_task(tid, pid, team["owner"]["id"], target_id)
        finally:
            session.close()

    def mutate_member():
        session = SessionLocal()
        try:
            service = get_project_service(session)
            if action == "remove":
                service.remove_project_member(pid, team["owner"]["id"], target_id)
            else:
                service.update_project_member_role(
                    pid, team["owner"]["id"], target_id, "viewer"
                )
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_assign = pool.submit(assign)
        try:
            assert assign_locked.wait(timeout=5)
            f_mutate = pool.submit(mutate_member)
            done, _ = wait({f_mutate}, timeout=0.2)
            assert not done
        finally:
            allow_assign_commit.set()

        f_assign.result(timeout=5)
        f_mutate.result(timeout=5)

    db_session.expire_all()
    assert db_session.get(Task, tid).assigned_to is None


def test_repeat_assign_and_member_removal_do_not_deadlock(
    client, db_session, team
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from app.api.dependencies import get_project_service, get_task_service
    from app.core.database import SessionLocal
    from app.models.task import Task

    pid = team["project_id"]
    target_id = team["member1"]["id"]
    task = _create_task(client, team, actor="owner", title="No deadlock")
    tid = task["id"]
    assert (
        client.patch(
            f"/api/v1/tasks/{tid}/assignee",
            params={"project_id": pid},
            headers=team["owner"]["headers"],
            json={"user_id": target_id},
        ).status_code
        == 200
    )
    _clear_notifications(db_session)
    db_session.commit()

    share_locked = Event()
    allow_continue = Event()

    def assign():
        session = SessionLocal()
        try:
            service = get_task_service(session)
            original_can_assign = service.project_service.can_be_assigned

            def paused_can_assign(project_id, user_id):
                allowed = original_can_assign(project_id, user_id)
                share_locked.set()
                assert allow_continue.wait(timeout=5)
                return allowed

            service.project_service.can_be_assigned = paused_can_assign
            service.assign_task(tid, pid, team["owner"]["id"], target_id)
        finally:
            session.close()

    def remove():
        session = SessionLocal()
        try:
            service = get_project_service(session)
            service.remove_project_member(pid, team["owner"]["id"], target_id)
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_assign = pool.submit(assign)
        try:
            assert share_locked.wait(timeout=5)
            f_remove = pool.submit(remove)
        finally:
            allow_continue.set()

        f_assign.result(timeout=5)
        f_remove.result(timeout=5)

    db_session.expire_all()
    assert db_session.get(Task, tid).assigned_to is None
