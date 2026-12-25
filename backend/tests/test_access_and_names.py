import pytest
from sqlalchemy.exc import IntegrityError

from app.core.database import engine
from app.models.user import User
from app.repositories.project_repository import ProjectRepository


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("GET", "/api/v1/projects/{id}", None),
        ("GET", "/api/v1/projects/{id}/members", None),
        ("POST", "/api/v1/projects/{id}/members", {"user_id": 1}),
        ("PATCH", "/api/v1/projects/{id}/members/1", {"role": "viewer"}),
        ("DELETE", "/api/v1/projects/{id}/members/1", None),
        ("GET", "/api/v1/tasks/?project_id={id}", None),
    ],
)
def test_non_member_cannot_tell_if_project_exists(
    client, user_factory, method, path, body
):
    owner = user_factory("real_owner")
    outsider = user_factory("outsider")
    project_id = client.post(
        "/api/v1/projects/", headers=owner["headers"], json={"name": "Hidden"}
    ).json()["id"]

    real, missing = [
        client.request(
            method,
            path.format(id=pid),
            headers=outsider["headers"],
            json=body,
        )
        for pid in (project_id, 999999)
    ]

    assert real.status_code == missing.status_code == 404
    assert real.json() == missing.json() == {"detail": "Project not found"}


def test_duplicate_membership_from_a_race_is_reported(
    client, user_factory, db_session
):
    owner = user_factory("race_owner")
    project_id = client.post(
        "/api/v1/projects/", headers=owner["headers"], json={"name": "Race"}
    ).json()["id"]

    # Calling the repository directly skips the service's duplicate check,
    # as a second simultaneous request would
    with pytest.raises(ValueError, match="already a project member"):
        ProjectRepository(db_session).add_member(
            project_id, owner["id"], "member"
        )


def test_username_is_unique_regardless_of_case(client, user_factory):
    user_factory("Alice")

    response = client.post(
        "/api/v1/users/register",
        json={
            "username": "alice",
            "email": "other@example.com",
            "password": "TestPassword@123",
        },
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Username is already taken"}


def test_database_rejects_case_only_duplicates(db_session):
    for name in ("Bob", "bob"):
        db_session.add(
            User(
                username=name,
                email=f"{len(db_session.new)}{name}@x.com",
                hashed_password="x",
            )
        )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_sql_values_are_never_logged():
    assert engine.hide_parameters is True
