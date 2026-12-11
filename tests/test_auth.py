from __future__ import annotations

from tests.utils import PASSWORD


async def test_register_login_and_profile(client):
    register = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "New.User@Example.com",
            "password": PASSWORD,
            "full_name": "New User",
            "state_jurisdiction": "ny",
        },
    )
    assert register.status_code == 201, register.text
    body = register.json()
    assert body["email"] == "new.user@example.com"
    assert body["state_jurisdiction"] == "NY"
    assert body["role"] == "USER"
    assert "password" not in body

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "new.user@example.com", "password": PASSWORD},
    )
    assert login.status_code == 200, login.text
    tokens = login.json()
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"] and tokens["refresh_token"]

    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "new.user@example.com"


async def test_duplicate_email_is_rejected(client):
    payload = {"email": "dupe@example.com", "password": PASSWORD}
    first = await client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201
    second = await client.post(
        "/api/v1/auth/register",
        json={**payload, "email": "DUPE@example.com"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "conflict"


async def test_invalid_credentials_and_missing_token(client):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "badlogin@example.com", "password": PASSWORD},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "badlogin@example.com", "password": "wrong-password"},
    )
    assert login.status_code == 401
    assert login.json()["error"]["code"] == "unauthorized"

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 401
    assert me.headers.get("www-authenticate") == "Bearer"


async def test_refresh_and_logout_revoke_tokens(client):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "session@example.com", "password": PASSWORD},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "session@example.com", "password": PASSWORD},
    )
    tokens = login.json()

    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200, refreshed.text
    new_access = refreshed.json()["access_token"]

    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"}
    )
    assert me.status_code == 200

    logout = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {new_access}"},
        json={"refresh_token": refreshed.json()["refresh_token"]},
    )
    assert logout.status_code == 200

    after_logout = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"}
    )
    assert after_logout.status_code == 401

    refresh_after_logout = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refreshed.json()["refresh_token"]},
    )
    assert refresh_after_logout.status_code == 401


async def test_registration_validation(client):
    short_password = await client.post(
        "/api/v1/auth/register",
        json={"email": "short@example.com", "password": "short"},
    )
    assert short_password.status_code == 422

    bad_state = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "state@example.com",
            "password": PASSWORD,
            "state_jurisdiction": "California",
        },
    )
    assert bad_state.status_code == 422
