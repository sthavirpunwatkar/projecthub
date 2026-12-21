
def test_register_user(client):
    response = client.post(
        "/api/v1/users/register",
        json={
            "username": "test_user",
            "email": "test@example.com",
            "password": "TestPassword@123",
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["username"] == "test_user"
    assert data["email"] == "test@example.com"
    assert data["is_active"] is True

    assert "password" not in data
    assert "hashed_password" not in data


def test_register_duplicate_email(client):
    payload = {
        "username": "test_user",
        "email": "test@example.com",
        "password": "TestPassword@123",
    }

    client.post("/api/v1/users/register", json=payload)

    response = client.post(
        "/api/v1/users/register",
        json={
            **payload,
            "username": "another_user",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Email is already registered"


def test_register_duplicate_username(client):
    payload = {
        "username": "test_user",
        "email": "test@example.com",
        "password": "TestPassword@123",
    }

    client.post("/api/v1/users/register", json=payload)

    response = client.post(
        "/api/v1/users/register",
        json={
            **payload,
            "email": "another@example.com",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Username is already taken"


def test_login_with_username(client):
    client.post(
        "/api/v1/users/register",
        json={
            "username": "test_user",
            "email": "test@example.com",
            "password": "TestPassword@123",
        },
    )

    response = client.post(
        "/api/v1/users/login",
        data={
            "username": "test_user",
            "password": "TestPassword@123",
        },
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_login_with_email(client):
    client.post(
        "/api/v1/users/register",
        json={
            "username": "test_user",
            "email": "test@example.com",
            "password": "TestPassword@123",
        },
    )

    response = client.post(
        "/api/v1/users/login",
        data={
            "username": "test@example.com",
            "password": "TestPassword@123",
        },
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]