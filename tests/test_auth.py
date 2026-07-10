"""Tests for registration, login, refresh, logout, and password reset."""


class TestRegistration:
    async def test_register_success(self, client):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@example.com",
                "full_name": "Alice Example",
                "password": "SecurePass123!",
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["user"]["email"] == "alice@example.com"
        assert body["user"]["role"] == "member"
        assert "access_token" in body["tokens"]
        assert "refresh_token" in body["tokens"]

    async def test_register_duplicate_email_conflicts(self, client, register_user):
        await register_user(email="bob@example.com")
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "bob@example.com",
                "full_name": "Bob Duplicate",
                "password": "SecurePass123!",
            },
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "conflict"

    async def test_register_weak_password_rejected(self, client):
        response = await client.post(
            "/api/v1/auth/register",
            json={"email": "weak@example.com", "full_name": "Weak", "password": "short"},
        )
        assert response.status_code == 422


class TestLogin:
    async def test_login_success(self, client):
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "carol@example.com",
                "full_name": "Carol",
                "password": "SecurePass123!",
            },
        )
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "carol@example.com", "password": "SecurePass123!"},
        )
        assert response.status_code == 200
        assert "access_token" in response.json()["tokens"]

    async def test_login_wrong_password_rejected(self, client, register_user):
        body, _ = await register_user(email="dave@example.com")
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "dave@example.com", "password": "WrongPassword!"},
        )
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "authentication_error"

    async def test_login_unknown_email_rejected(self, client):
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "ghost@example.com", "password": "whatever123"},
        )
        assert response.status_code == 401


class TestMe:
    async def test_get_me_requires_auth(self, client):
        response = await client.get("/api/v1/auth/me")
        assert response.status_code == 401

    async def test_get_me_returns_current_user(self, client, register_user):
        body, headers = await register_user(email="erin@example.com")
        response = await client.get("/api/v1/auth/me", headers=headers)
        assert response.status_code == 200
        assert response.json()["email"] == "erin@example.com"


class TestRefreshAndLogout:
    async def test_refresh_rotates_tokens(self, client, register_user):
        body, _ = await register_user(email="frank@example.com")
        old_refresh = body["tokens"]["refresh_token"]

        response = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
        assert response.status_code == 200
        new_tokens = response.json()
        assert new_tokens["access_token"] != body["tokens"]["access_token"]
        assert new_tokens["refresh_token"] != old_refresh

        # The old refresh token must now be rejected (rotation/revocation).
        reuse_response = await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": old_refresh}
        )
        assert reuse_response.status_code == 401

    async def test_logout_revokes_refresh_token(self, client, register_user):
        body, _ = await register_user(email="grace@example.com")
        refresh_token = body["tokens"]["refresh_token"]

        logout_response = await client.post(
            "/api/v1/auth/logout", json={"refresh_token": refresh_token}
        )
        assert logout_response.status_code == 200

        reuse_response = await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
        )
        assert reuse_response.status_code == 401

    async def test_refresh_with_garbage_token_rejected(self, client):
        response = await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": "not-a-real-token"}
        )
        assert response.status_code == 401


class TestPasswordReset:
    async def test_password_reset_request_always_returns_generic_message(self, client):
        response = await client.post(
            "/api/v1/auth/password-reset/request", json={"email": "unknown@example.com"}
        )
        assert response.status_code == 200
        assert "message" in response.json()

    async def test_password_reset_confirm_invalid_token_rejected(self, client):
        response = await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"reset_token": "invalid", "new_password": "NewSecurePass123!"},
        )
        assert response.status_code == 401
