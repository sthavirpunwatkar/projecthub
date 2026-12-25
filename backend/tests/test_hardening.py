from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest

from app.core import rate_limit


# --- Validation errors must not echo submitted values ---

@pytest.mark.parametrize(
    "change, secret, field",
    [
        ({"password": "Sh0rt!x"}, "Sh0rt!x", "password"),
        ({"passwrd": "Typo-Secret-99"}, "Typo-Secret-99", "passwrd"),
    ],
    ids=["short-password", "misspelled-field"],
)
def test_validation_errors_do_not_echo_input(client, change, secret, field):
    payload = {
        "username": "echo_user",
        "email": "echo@example.com",
        "password": "TestPassword@123",
        **change,
    }

    response = client.post("/api/v1/users/register", json=payload)

    assert response.status_code == 422
    assert secret not in response.text

    details = response.json()["error"]["details"]
    assert [error["loc"] for error in details] == [["body", field]]
    assert all("input" not in error for error in details)


# --- Tied values must still page in a fixed order ---

@pytest.mark.parametrize("order", ["asc", "desc"])
@pytest.mark.parametrize(
    "sort_by", ["created_at", "due_date", "priority", "title"]
)
def test_pagination_is_stable_for_ties(client, user_factory, sort_by, order):
    headers = user_factory("page_user")["headers"]
    project_id = client.post(
        "/api/v1/projects/", headers=headers, json={"name": "Paging"}
    ).json()["id"]
    body = {
        "title": "Same title",
        "priority": "medium",
        "due_date": (date.today() + timedelta(days=7)).isoformat(),
    }

    ids = []
    for _ in range(5):
        response = client.post(
            "/api/v1/tasks/",
            headers=headers,
            params={"project_id": project_id},
            json=body,
        )
        assert response.status_code == 201
        ids.append(response.json()["id"])

    seen = []
    for skip in (0, 2, 4):
        response = client.get(
            "/api/v1/tasks/",
            headers=headers,
            params={
                "project_id": project_id,
                "sort_by": sort_by,
                "order": order,
                "skip": skip,
                "limit": 2,
            },
        )
        assert response.status_code == 200
        seen += [task["id"] for task in response.json()]

    assert seen == sorted(ids, reverse=order == "desc")


# --- Login limiter ---

def test_one_client_cannot_spray_many_accounts(client):
    def attempt(number):
        return client.post(
            "/api/v1/users/login",
            data={"username": f"user_{number}", "password": "wrong-password"},
        ).status_code

    limit = rate_limit.MAX_CLIENT_FAILURES

    assert [attempt(n) for n in range(limit)] == [401] * limit
    assert attempt(limit) == 429


def test_parallel_attempts_cannot_exceed_limit():
    with ThreadPoolExecutor(max_workers=20) as pool:
        tickets = list(
            pool.map(
                lambda _: rate_limit.acquire("1.1.1.1", "alice"), range(100)
            )
        )

    allowed = [t for t in tickets if t is not None]
    assert len(allowed) == rate_limit.MAX_ACCOUNT_FAILURES


def test_successful_logins_do_not_use_up_the_limit():
    for _ in range(rate_limit.MAX_CLIENT_FAILURES * 2):
        ticket = rate_limit.acquire("1.1.1.1", "alice")
        assert ticket is not None
        rate_limit.succeed("1.1.1.1", "alice", ticket)

    assert rate_limit._attempts == {}


def test_expired_entries_are_removed(monkeypatch):
    now = 1000.0
    monkeypatch.setattr(rate_limit, "monotonic", lambda: now)

    for _ in range(rate_limit.MAX_ACCOUNT_FAILURES):
        rate_limit.acquire("1.1.1.1", "old_account")
    assert rate_limit.acquire("1.1.1.1", "old_account") is None

    now += rate_limit.WINDOW_SECONDS + 1
    assert rate_limit.acquire("2.2.2.2", "new_account") is not None

    assert set(rate_limit._attempts) == {
        ("account", "2.2.2.2", "new_account"),
        ("client", "2.2.2.2"),
    }
