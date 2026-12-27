from datetime import date, timedelta

import pytest

URL = "/api/v1/tasks/assigned-to-me"


def make_project(client, owner, members=()):
    project_id = client.post(
        "/api/v1/projects/", headers=owner["headers"], json={"name": "Work"}
    ).json()["id"]

    for user in members:
        response = client.post(
            f"/api/v1/projects/{project_id}/members",
            headers=owner["headers"],
            json={"user_id": user["id"]},
        )
        assert response.status_code == 201

    return project_id


def make_task(client, owner, project_id, assignee=None, days=7):
    response = client.post(
        "/api/v1/tasks/",
        headers=owner["headers"],
        params={"project_id": project_id},
        json={
            "title": "Some task",
            "due_date": (date.today() + timedelta(days=days)).isoformat(),
        },
    )
    assert response.status_code == 201
    task_id = response.json()["id"]

    if assignee:
        response = client.patch(
            f"/api/v1/tasks/{task_id}/assignee",
            headers=owner["headers"],
            params={"project_id": project_id},
            json={"user_id": assignee["id"]},
        )
        assert response.status_code == 200

    return task_id


def my_tasks(client, user, **params):
    response = client.get(URL, headers=user["headers"], params=params)
    assert response.status_code == 200
    return [(task["id"], task["project_id"]) for task in response.json()]


def test_lists_only_my_tasks_across_projects_by_due_date(client, user_factory):
    me = user_factory("me_user")
    boss = user_factory("boss_user")
    other = user_factory("other_user")
    first = make_project(client, boss, [me, other])
    second = make_project(client, boss, [me])

    later = make_task(client, boss, first, assignee=me, days=10)
    sooner = make_task(client, boss, second, assignee=me, days=2)
    make_task(client, boss, first, assignee=other)
    make_task(client, boss, first)

    assert my_tasks(client, me) == [(sooner, second), (later, first)]


def test_tasks_i_created_but_did_not_take_are_not_listed(client, user_factory):
    creator = user_factory("creator_user")
    helper = user_factory("helper_user")
    project_id = make_project(client, creator, [helper])
    make_task(client, creator, project_id, assignee=helper)

    assert my_tasks(client, creator) == []


def test_removed_member_no_longer_sees_the_task(client, user_factory):
    owner = user_factory("owner_user")
    member = user_factory("member_user")
    project_id = make_project(client, owner, [member])
    make_task(client, owner, project_id, assignee=member)
    assert len(my_tasks(client, member)) == 1

    response = client.delete(
        f"/api/v1/projects/{project_id}/members/{member['id']}",
        headers=owner["headers"],
    )
    assert response.status_code == 204

    assert my_tasks(client, member) == []


def test_pagination(client, user_factory):
    owner = user_factory("owner_user")
    project_id = make_project(client, owner)
    ids = [
        make_task(client, owner, project_id, assignee=owner)
        for _ in range(3)
    ]

    pages = my_tasks(client, owner, limit=2) + my_tasks(
        client, owner, skip=2, limit=2
    )

    assert [task_id for task_id, _ in pages] == ids


@pytest.mark.parametrize("params", [{"skip": -1}, {"limit": 0}, {"limit": 101}])
def test_invalid_pagination_is_rejected(client, user_factory, params):
    user = user_factory("page_user")

    response = client.get(URL, headers=user["headers"], params=params)

    assert response.status_code == 422


def test_requires_authentication(client):
    assert client.get(URL).status_code == 401
