import pytest
from datetime import date, datetime, timedelta
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def comments_url(project_id, task_id):
    return f"/api/v1/projects/{project_id}/tasks/{task_id}/comments"


# Fixtures for this test file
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


def test_create_comment(authenticated_client, project_id, task_id):
    response = authenticated_client.post(
        comments_url(project_id, task_id),
        json={"content": "This is a test comment"},
    )

    assert response.status_code == 201

    data = response.json()
    assert data["id"] is not None
    assert data["content"] == "This is a test comment"
    assert data["task_id"] == task_id
    assert data["author"]["username"] == "task_test_user"
    assert "created_at" in data
    assert "updated_at" in data


def test_get_comments(authenticated_client, project_id, task_id):
    # First create a comment
    authenticated_client.post(
        comments_url(project_id, task_id),
        json={"content": "First comment"},
    )

    response = authenticated_client.get(comments_url(project_id, task_id))

    assert response.status_code == 200
    comments = response.json()
    assert len(comments) == 1
    assert comments[0]["content"] == "First comment"


def test_get_comments_with_pagination(authenticated_client, project_id, task_id):
    # Create 5 comments
    for i in range(5):
        authenticated_client.post(
            comments_url(project_id, task_id),
            json={"content": f"Comment {i}"},
        )

    # Get first 2
    response = authenticated_client.get(
        comments_url(project_id, task_id),
        params={"skip": 0, "limit": 2},
    )

    assert response.status_code == 200
    comments = response.json()
    assert len(comments) == 2


def test_update_comment(authenticated_client, project_id, task_id):
    # Create a comment first
    response = authenticated_client.post(
        comments_url(project_id, task_id),
        json={"content": "Original content"},
    )

    comment_id = response.json()["id"]

    # Update the comment
    response = authenticated_client.patch(
        f"{comments_url(project_id, task_id)}/{comment_id}",
        json={"content": "Updated content"},
    )

    assert response.status_code == 200
    assert response.json()["content"] == "Updated content"


def test_delete_comment(authenticated_client, project_id, task_id):
    # Create a comment first
    response = authenticated_client.post(
        comments_url(project_id, task_id),
        json={"content": "To be deleted"},
    )

    comment_id = response.json()["id"]
    comment_url = f"{comments_url(project_id, task_id)}/{comment_id}"

    # Delete the comment
    response = authenticated_client.delete(comment_url)

    assert response.status_code == 204

    # Verify it's deleted
    response = authenticated_client.get(comments_url(project_id, task_id))
    assert response.json() == []

    response = authenticated_client.delete(comment_url)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "COMMENT_NOT_FOUND"


def test_viewer_cannot_create_comment(client, user_factory):
    """Viewer role cannot create comments."""
    owner = user_factory("comment_owner")
    viewer = user_factory("comment_viewer")

    # Create project and add viewer
    response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Test Project"},
    )
    project_id = response.json()["id"]

    response = client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=owner["headers"],
        json={"user_id": viewer["id"], "role": "viewer"},
    )
    assert response.status_code == 201

    # Create a task
    response = client.post(
        "/api/v1/tasks/",
        headers=owner["headers"],
        params={"project_id": project_id},
        json={
            "title": "Test Task",
            "due_date": (date.today() + timedelta(days=7)).isoformat(),
        },
    )
    task_id = response.json()["id"]

    # Viewer tries to create a comment
    response = client.post(
        comments_url(project_id, task_id),
        headers=viewer["headers"],
        json={"content": "Unauthorized comment"},
    )
    assert response.status_code == 403


def test_non_member_cannot_create_comment(client, user_factory):
    """Non-members cannot create comments."""
    owner = user_factory("comment_owner2")
    outsider = user_factory("outsider")

    # Create project
    response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Test Project"},
    )
    project_id = response.json()["id"]

    # Create a task
    response = client.post(
        "/api/v1/tasks/",
        headers=owner["headers"],
        params={"project_id": project_id},
        json={
            "title": "Test Task",
            "due_date": (date.today() + timedelta(days=7)).isoformat(),
        },
    )
    task_id = response.json()["id"]

    # Outsider tries to create a comment
    response = client.post(
        comments_url(project_id, task_id),
        headers=outsider["headers"],
        json={"content": "Unauthorized comment"},
    )
    assert response.status_code == 404


def test_comment_cannot_be_accessed_via_another_project(client, user_factory):
    """Verify comments are isolated to their parent project."""
    owner1 = user_factory("owner1")
    owner2 = user_factory("owner2")

    # Create project 1 and a task
    response = client.post(
        "/api/v1/projects/",
        headers=owner1["headers"],
        json={"name": "Project 1"},
    )
    project1_id = response.json()["id"]

    response = client.post(
        "/api/v1/tasks/",
        headers=owner1["headers"],
        params={"project_id": project1_id},
        json={
            "title": "Task in Project 1",
            "due_date": (date.today() + timedelta(days=7)).isoformat(),
        },
    )
    task1_id = response.json()["id"]

    # Create a comment on task 1
    response = client.post(
        comments_url(project1_id, task1_id),
        headers=owner1["headers"],
        json={"content": "Comment in Project 1"},
    )
    comment_id = response.json()["id"]

    # Create project 2
    response = client.post(
        "/api/v1/projects/",
        headers=owner2["headers"],
        json={"name": "Project 2"},
    )
    project2_id = response.json()["id"]

    # Try to access the comment via project 2
    url = comments_url(project2_id, task1_id)

    response = client.get(url, headers=owner2["headers"])
    # Should return 404 because the task is not in this project
    assert response.status_code == 404

    response = client.patch(
        f"{url}/{comment_id}",
        headers=owner2["headers"],
        json={"content": "Hijacked"},
    )
    assert response.status_code == 404


# --- Shared setup for role and edge-case tests ---

@pytest.fixture
def team(client, user_factory):
    """A project with every role, one outsider and one task."""
    names = ("owner", "admin", "member", "member2", "viewer", "outsider")
    users = {name: user_factory(f"{name}_user") for name in names}
    owner = users["owner"]["headers"]

    project_id = client.post(
        "/api/v1/projects/", headers=owner, json={"name": "Comments"}
    ).json()["id"]

    roles = {
        "admin": "admin",
        "member": "member",
        "member2": "member",
        "viewer": "viewer",
    }
    for name, role in roles.items():
        response = client.post(
            f"/api/v1/projects/{project_id}/members",
            headers=owner,
            json={"user_id": users[name]["id"], "role": role},
        )
        assert response.status_code == 201

    team = {**users, "project_id": project_id}
    team["task_id"] = new_task(client, team)
    return team


def new_task(client, team):
    response = client.post(
        "/api/v1/tasks/",
        headers=team["owner"]["headers"],
        params={"project_id": team["project_id"]},
        json={
            "title": "Discussed task",
            "due_date": (date.today() + timedelta(days=7)).isoformat(),
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def team_url(team, comment_id=None):
    url = comments_url(team["project_id"], team["task_id"])
    return url if comment_id is None else f"{url}/{comment_id}"


def add_comment(client, team, actor="member", content="Hello"):
    response = client.post(
        team_url(team),
        headers=team[actor]["headers"],
        json={"content": content},
    )
    assert response.status_code == 201
    return response.json()


def listed(client, team, **params):
    response = client.get(
        team_url(team), headers=team["owner"]["headers"], params=params
    )
    assert response.status_code == 200
    return response.json()


def every_operation(client, team, comment_id, headers):
    """Status codes for list, create, edit and delete."""
    body = {"content": "Attempt"}
    return [
        client.get(team_url(team), headers=headers).status_code,
        client.post(team_url(team), headers=headers, json=body).status_code,
        client.patch(
            team_url(team, comment_id), headers=headers, json=body
        ).status_code,
        client.delete(
            team_url(team, comment_id), headers=headers
        ).status_code,
    ]


# --- Roles ---

@pytest.mark.parametrize("actor", ["owner", "admin", "member"])
def test_writers_create_comments_as_themselves(client, team, actor):
    comment = add_comment(client, team, actor=actor)

    # Exactly these fields: no email or other private data
    assert comment["author"] == {
        "id": team[actor]["id"],
        "username": f"{actor}_user",
    }


def test_viewer_can_read_comments(client, team):
    add_comment(client, team)

    response = client.get(team_url(team), headers=team["viewer"]["headers"])

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_viewer_cannot_edit_or_delete(client, team):
    comment = add_comment(client, team)

    codes = every_operation(
        client, team, comment["id"], team["viewer"]["headers"]
    )

    assert codes == [200, 403, 403, 403]
    assert listed(client, team) == [comment]


def test_author_demoted_to_viewer_becomes_read_only(client, team):
    comment = add_comment(client, team)
    response = client.patch(
        f"/api/v1/projects/{team['project_id']}"
        f"/members/{team['member']['id']}",
        headers=team["owner"]["headers"],
        json={"role": "viewer"},
    )
    assert response.status_code == 200

    codes = every_operation(
        client, team, comment["id"], team["member"]["headers"]
    )

    assert codes == [200, 403, 403, 403]
    assert listed(client, team) == [comment]


def test_non_member_has_no_access(client, team):
    comment = add_comment(client, team)

    codes = every_operation(
        client, team, comment["id"], team["outsider"]["headers"]
    )

    assert codes == [404, 404, 404, 404]
    assert listed(client, team) == [comment]


def test_removed_member_loses_access_but_comment_stays(client, team):
    comment = add_comment(client, team)
    response = client.delete(
        f"/api/v1/projects/{team['project_id']}"
        f"/members/{team['member']['id']}",
        headers=team["owner"]["headers"],
    )
    assert response.status_code == 204

    codes = every_operation(
        client, team, comment["id"], team["member"]["headers"]
    )

    assert codes == [404, 404, 404, 404]
    assert listed(client, team) == [comment]


def test_authentication_is_required(client, team):
    comment = add_comment(client, team)

    codes = every_operation(client, team, comment["id"], headers={})

    assert codes == [401, 401, 401, 401]


# --- Ownership and moderation ---

@pytest.mark.parametrize("actor", ["owner", "admin", "member"])
def test_authors_edit_and_delete_their_own(client, team, actor):
    url = team_url(team, add_comment(client, team, actor=actor)["id"])
    headers = team[actor]["headers"]

    edited = client.patch(url, headers=headers, json={"content": "Edited"})
    deleted = client.delete(url, headers=headers)

    assert edited.status_code == 200
    assert deleted.status_code == 204


@pytest.mark.parametrize("actor", ["owner", "admin", "member2"])
def test_nobody_edits_another_users_comment(client, team, actor):
    comment = add_comment(client, team)

    response = client.patch(
        team_url(team, comment["id"]),
        headers=team[actor]["headers"],
        json={"content": "Rewritten"},
    )

    assert response.status_code == 403
    assert listed(client, team) == [comment]


@pytest.mark.parametrize(
    "actor, author",
    [
        ("owner", "member"),
        ("admin", "member"),
        ("admin", "owner"),
        ("owner", "admin"),
    ],
)
def test_owner_and_admin_moderate_by_deleting(client, team, actor, author):
    comment = add_comment(client, team, actor=author)

    response = client.delete(
        team_url(team, comment["id"]), headers=team[actor]["headers"]
    )

    assert response.status_code == 204
    assert listed(client, team) == []


@pytest.mark.parametrize("author", ["member2", "owner"])
def test_member_cannot_delete_another_users_comment(client, team, author):
    comment = add_comment(client, team, actor=author)

    response = client.delete(
        team_url(team, comment["id"]), headers=team["member"]["headers"]
    )

    assert response.status_code == 403
    assert listed(client, team) == [comment]


# --- Invalid IDs ---

def test_comment_is_not_reachable_through_another_task(client, team):
    comment = add_comment(client, team)
    other_task = new_task(client, team)
    url = f"{comments_url(team['project_id'], other_task)}/{comment['id']}"
    headers = team["owner"]["headers"]

    edited = client.patch(url, headers=headers, json={"content": "Moved"})
    deleted = client.delete(url, headers=headers)

    assert edited.status_code == 404
    assert deleted.json()["error"]["code"] == "COMMENT_NOT_FOUND"
    assert listed(client, team) == [comment]


@pytest.mark.parametrize(
    "field, value, expected",
    [
        ("project_id", 999999, 404),
        ("project_id", 99999999999, 422),
        ("task_id", 999999, 404),
        ("task_id", 0, 422),
        ("task_id", "abc", 422),
        ("task_id", 99999999999, 422),
    ],
)
def test_invalid_project_or_task_id(client, team, field, value, expected):
    url = team_url({**team, field: value})

    response = client.get(url, headers=team["owner"]["headers"])

    assert response.status_code == expected


@pytest.mark.parametrize(
    "comment_id, expected",
    [(999999, 404), (0, 422), ("abc", 422), (99999999999, 422)],
)
def test_invalid_comment_id(client, team, comment_id, expected):
    response = client.delete(
        team_url(team, comment_id), headers=team["owner"]["headers"]
    )

    assert response.status_code == expected


# --- Content, timestamps and pagination ---

@pytest.mark.parametrize(
    "body",
    [
        {},
        {"content": None},
        {"content": "   "},
        {"content": "x" * 2001},
        {"content": "bad\x00byte"},
        {"content": "Hi", "user_id": 1},
    ],
)
def test_invalid_body_is_rejected(client, team, body):
    comment = add_comment(client, team)
    headers = team["member"]["headers"]

    created = client.post(team_url(team), headers=headers, json=body)
    edited = client.patch(
        team_url(team, comment["id"]), headers=headers, json=body
    )

    assert created.status_code == 422
    assert edited.status_code == 422
    assert listed(client, team) == [comment]


def test_content_is_trimmed_before_the_length_check(client, team):
    comment = add_comment(client, team, content=f"  {'x' * 2000}  ")

    assert comment["content"] == "x" * 2000


def test_editing_moves_only_updated_at(client, team):
    created = add_comment(client, team)
    assert created["updated_at"] == created["created_at"]

    edited = client.patch(
        team_url(team, created["id"]),
        headers=team["member"]["headers"],
        json={"content": "Edited"},
    ).json()

    assert edited["created_at"] == created["created_at"]
    assert datetime.fromisoformat(
        edited["updated_at"].replace("Z", "+00:00")
    ) > datetime.fromisoformat(
        created["updated_at"].replace("Z", "+00:00")
    )


def test_pages_are_oldest_first_with_stable_ties(client, team, db_session):
    ids = [add_comment(client, team)["id"] for _ in range(5)]

    def pages():
        return [
            [c["id"] for c in listed(client, team, skip=skip, limit=2)]
            for skip in (0, 2, 4, 6)
        ]

    expected = [ids[0:2], ids[2:4], ids[4:], []]
    assert pages() == expected

    # With identical timestamps the ID must decide the order
    db_session.execute(text("UPDATE comments SET created_at = now()"))
    db_session.commit()
    assert pages() == expected


@pytest.mark.parametrize("params", [{"skip": -1}, {"limit": 0}, {"limit": 101}])
def test_invalid_pagination(client, team, params):
    response = client.get(
        team_url(team), headers=team["owner"]["headers"], params=params
    )

    assert response.status_code == 422


# --- Deletion behavior ---

def test_deleting_a_task_deletes_its_comments(client, team, db_session):
    add_comment(client, team)

    response = client.delete(
        f"/api/v1/tasks/{team['task_id']}",
        headers=team["owner"]["headers"],
        params={"project_id": team["project_id"]},
    )

    assert response.status_code == 204
    assert db_session.scalar(text("SELECT count(*) FROM comments")) == 0


def test_comment_author_cannot_be_deleted(client, team, db_session):
    add_comment(client, team)

    with pytest.raises(IntegrityError):
        db_session.execute(
            text("DELETE FROM users WHERE id = :id"),
            {"id": team["member"]["id"]},
        )

    db_session.rollback()
