def test_project_creator_becomes_owner(
    client,
    user_factory,
):
    owner = user_factory("project_owner")

    response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={
            "name": "Test Project",
            "description": "Testing project ownership",
        },
    )

    assert response.status_code == 201

    project_id = response.json()["id"]

    members_response = client.get(
        f"/api/v1/projects/{project_id}/members",
        headers=owner["headers"],
    )

    assert members_response.status_code == 200

    members = members_response.json()

    assert len(members) == 1
    assert members[0]["user_id"] == owner["id"]
    assert members[0]["role"] == "owner"


def test_owner_can_add_member(client, user_factory):
    owner = user_factory("owner_user")
    member = user_factory("member_user")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={
            "name": "Team Project",
            "description": "Testing membership",
        },
    )

    project_id = project_response.json()["id"]

    response = client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=owner["headers"],
        json={
            "user_id": member["id"],
            "role": "member",
        },
    )

    assert response.status_code == 201
    assert response.json()["user_id"] == member["id"]
    assert response.json()["role"] == "member"


def test_member_cannot_add_another_member(client, user_factory):
    owner = user_factory("owner_user")
    member = user_factory("member_user")
    another_user = user_factory("another_user")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={
            "name": "Restricted Project",
        },
    )

    project_id = project_response.json()["id"]

    # Owner adds the first member
    client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=owner["headers"],
        json={
            "user_id": member["id"],
            "role": "member",
        },
    )

    # Member tries to add another user
    response = client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=member["headers"],
        json={
            "user_id": another_user["id"],
            "role": "member",
        },
    )

    assert response.status_code == 403


def test_admin_cannot_assign_admin_role(client, user_factory):
    owner = user_factory("owner_user")
    admin = user_factory("admin_user")
    another_user = user_factory("another_user")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Admin Permission Project"},
    )

    project_id = project_response.json()["id"]

    # Owner promotes the first user to admin
    promote_response = client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=owner["headers"],
        json={
            "user_id": admin["id"],
            "role": "admin",
        },
    )

    assert promote_response.status_code == 201

    # Admin attempts to assign another admin role
    response = client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=admin["headers"],
        json={
            "user_id": another_user["id"],
            "role": "admin",
        },
    )

    assert response.status_code == 403

def test_admin_can_add_regular_member(client, user_factory):
    owner = user_factory("owner_user")
    admin = user_factory("admin_user")
    member = user_factory("member_user")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Admin Member Project"},
    )

    project_id = project_response.json()["id"]

    client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=owner["headers"],
        json={
            "user_id": admin["id"],
            "role": "admin",
        },
    )

    response = client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=admin["headers"],
        json={
            "user_id": member["id"],
            "role": "member",
        },
    )

    assert response.status_code == 201
    assert response.json()["role"] == "member"


def test_owner_can_change_member_role(client, user_factory):
    owner = user_factory("owner_user")
    member = user_factory("member_user")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Role Test Project"},
    )

    project_id = project_response.json()["id"]

    client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=owner["headers"],
        json={
            "user_id": member["id"],
            "role": "member",
        },
    )

    response = client.patch(
        f"/api/v1/projects/{project_id}/members/{member['id']}",
        headers=owner["headers"],
        json={"role": "admin"},
    )

    assert response.status_code == 200
    assert response.json()["role"] == "admin"

def test_admin_cannot_change_member_role(client, user_factory):
    owner = user_factory("owner_user")
    admin = user_factory("admin_user")
    member = user_factory("member_user")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Restricted Role Project"},
    )

    project_id = project_response.json()["id"]

    for user, role in [(admin, "admin"), (member, "member")]:
        response = client.post(
            f"/api/v1/projects/{project_id}/members",
            headers=owner["headers"],
            json={
                "user_id": user["id"],
                "role": role,
            },
        )
        assert response.status_code == 201

    response = client.patch(
        f"/api/v1/projects/{project_id}/members/{member['id']}",
        headers=admin["headers"],
        json={"role": "viewer"},
    )

    assert response.status_code == 403


def test_owner_can_remove_member(client, user_factory):
    owner = user_factory("owner_user")
    member = user_factory("member_user")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Member Removal Project"},
    )

    project_id = project_response.json()["id"]

    client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=owner["headers"],
        json={
            "user_id": member["id"],
            "role": "member",
        },
    )

    response = client.delete(
        f"/api/v1/projects/{project_id}/members/{member['id']}",
        headers=owner["headers"],
    )

    assert response.status_code == 204

    # Confirm member is no longer in the project
    members_response = client.get(
        f"/api/v1/projects/{project_id}/members",
        headers=owner["headers"],
    )

    member_ids = [
        item["user_id"]
        for item in members_response.json()
    ]

    assert member["id"] not in member_ids

def test_owner_cannot_remove_themselves(client, user_factory):
    owner = user_factory("owner_user")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Owner Protection Project"},
    )

    project_id = project_response.json()["id"]

    response = client.delete(
        f"/api/v1/projects/{project_id}/members/{owner['id']}",
        headers=owner["headers"],
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Project owner cannot be removed"

def test_member_cannot_remove_another_member(client, user_factory):
    owner = user_factory("owner_user")
    member = user_factory("member_user")
    another_member = user_factory("another_member")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Removal Permission Project"},
    )

    project_id = project_response.json()["id"]

    for user in [member, another_member]:
        client.post(
            f"/api/v1/projects/{project_id}/members",
            headers=owner["headers"],
            json={
                "user_id": user["id"],
                "role": "member",
            },
        )

    response = client.delete(
        f"/api/v1/projects/{project_id}/members/{another_member['id']}",
        headers=member["headers"],
    )

    assert response.status_code == 403

def test_non_member_cannot_view_project(client, user_factory):
    owner = user_factory("owner_user")
    outsider = user_factory("outsider_user")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Private Project"},
    )

    project_id = project_response.json()["id"]

    response = client.get(
        f"/api/v1/projects/{project_id}",
        headers=outsider["headers"],
    )

    assert response.status_code == 404

def test_non_member_cannot_view_project_members(
    client,
    user_factory,
):
    owner = user_factory("owner_user")
    outsider = user_factory("outsider_user")

    project_response = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Private Members Project"},
    )

    project_id = project_response.json()["id"]

    response = client.get(
        f"/api/v1/projects/{project_id}/members",
        headers=outsider["headers"],
    )

    assert response.status_code == 404