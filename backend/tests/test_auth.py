"""Tests for authentication and role-based access (Module A)."""

import pytest

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models import AuditLog, UserRole


class TestPasswordHashing:
    def test_password_is_never_stored_in_plain_text(self, sales_user):
        assert "test-password-123" not in sales_user.hashed_password
        assert sales_user.hashed_password.startswith("$2b$")

    def test_same_password_produces_different_hashes(self):
        """Random salting: two users with the same password must not match."""
        assert hash_password("same-password-x") != hash_password("same-password-x")

    def test_verify_accepts_correct_and_rejects_wrong(self):
        stored = hash_password("correct-password")
        assert verify_password("correct-password", stored) is True
        assert verify_password("wrong-password", stored) is False

    def test_malformed_stored_hash_fails_closed(self):
        """A corrupt hash must deny access, not raise a 500."""
        assert verify_password("anything", "not-a-real-hash") is False


class TestLogin:
    def test_valid_credentials_return_a_token(self, client, sales_user):
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "sales@example.com", "password": "test-password-123"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["token_type"] == "bearer"
        assert body["user"]["role"] == "sales"

    def test_response_never_contains_the_password_hash(self, client, sales_user):
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "sales@example.com", "password": "test-password-123"},
        )
        assert "hashed_password" not in response.text
        assert "$2b$" not in response.text

    @pytest.mark.parametrize(
        "email,password",
        [
            ("sales@example.com", "wrong-password"),
            ("nobody@example.com", "test-password-123"),
        ],
    )
    def test_wrong_credentials_give_an_identical_vague_message(
        self, client, sales_user, email, password
    ):
        """A different message for an unknown email would leak which accounts exist."""
        response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert response.status_code == 401
        assert response.json()["error"]["message"] == "Incorrect email or password."

    def test_deactivated_account_cannot_sign_in(self, client, db, sales_user):
        sales_user.is_active = False
        db.commit()
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "sales@example.com", "password": "test-password-123"},
        )
        assert response.status_code == 401

    def test_login_is_recorded_in_the_audit_log(self, client, db, sales_user):
        client.post(
            "/api/v1/auth/login",
            json={"email": "sales@example.com", "password": "test-password-123"},
        )
        entries = db.query(AuditLog).filter(AuditLog.action == "login").all()
        assert len(entries) == 1
        assert entries[0].user_email == "sales@example.com"


class TestTokens:
    def test_expired_token_is_rejected_with_a_clear_message(self, client, sales_user):
        expired = create_access_token(str(sales_user.id), "sales", expires_minutes=-1)
        response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
        assert response.status_code == 401
        assert "expired" in response.json()["error"]["message"].lower()

    def test_tampered_token_is_rejected(self, client, sales_user, auth_headers):
        headers = auth_headers(sales_user)
        headers["Authorization"] = headers["Authorization"][:-4] + "aaaa"
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

    def test_token_carries_no_password(self, sales_user):
        payload = decode_access_token(create_access_token(str(sales_user.id), "sales"))
        assert set(payload) == {"sub", "role", "iat", "exp"}

    def test_missing_token_is_rejected(self, client):
        assert client.get("/api/v1/auth/me").status_code == 401


class TestRolePermissions:
    def test_admin_can_list_users(self, client, admin_user, auth_headers):
        response = client.get("/api/v1/users", headers=auth_headers(admin_user))
        assert response.status_code == 200

    @pytest.mark.parametrize("fixture_name", ["sales_user", "costing_user", "viewer_user"])
    def test_non_admin_roles_cannot_list_users(self, client, request, auth_headers, fixture_name):
        user = request.getfixturevalue(fixture_name)
        response = client.get("/api/v1/users", headers=auth_headers(user))
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "not_authorized"

    def test_error_explains_which_roles_are_allowed(self, client, sales_user, auth_headers):
        message = client.get("/api/v1/users", headers=auth_headers(sales_user)).json()["error"][
            "message"
        ]
        assert "sales" in message and "admin" in message


class TestUserAdministration:
    def test_admin_creates_a_user(self, client, admin_user, auth_headers):
        response = client.post(
            "/api/v1/users",
            headers=auth_headers(admin_user),
            json={
                "email": "New.Person@Example.com",
                "full_name": "New Person",
                "password": "another-password-1",
                "role": "costing",
            },
        )
        assert response.status_code == 201
        # Emails are lower-cased so the same person cannot register twice.
        assert response.json()["email"] == "new.person@example.com"

    def test_duplicate_email_is_refused(self, client, admin_user, sales_user, auth_headers):
        response = client.post(
            "/api/v1/users",
            headers=auth_headers(admin_user),
            json={
                "email": "sales@example.com",
                "full_name": "Duplicate",
                "password": "another-password-1",
                "role": "sales",
            },
        )
        assert response.status_code == 422
        assert "already exists" in response.json()["error"]["message"]

    def test_short_password_is_refused(self, client, admin_user, auth_headers):
        response = client.post(
            "/api/v1/users",
            headers=auth_headers(admin_user),
            json={"email": "x@example.com", "full_name": "X", "password": "short", "role": "sales"},
        )
        assert response.status_code == 422

    def test_admin_cannot_lock_themselves_out(self, client, admin_user, auth_headers):
        """Removing your own admin role would leave nobody able to manage users."""
        response = client.patch(
            f"/api/v1/users/{admin_user.id}",
            headers=auth_headers(admin_user),
            json={"role": "viewer"},
        )
        assert response.status_code == 422
        assert "your own administrator role" in response.json()["error"]["message"]

    def test_admin_cannot_deactivate_themselves(self, client, admin_user, auth_headers):
        response = client.patch(
            f"/api/v1/users/{admin_user.id}",
            headers=auth_headers(admin_user),
            json={"is_active": False},
        )
        assert response.status_code == 422

    def test_role_change_is_audited_field_by_field(self, client, db, admin_user, sales_user, auth_headers):
        client.patch(
            f"/api/v1/users/{sales_user.id}",
            headers=auth_headers(admin_user),
            json={"role": "costing"},
        )
        entry = db.query(AuditLog).filter(AuditLog.field_name == "role").one()
        assert entry.old_value == "sales"
        assert entry.new_value == "costing"


class TestPasswordChange:
    def test_user_changes_own_password(self, client, sales_user, auth_headers):
        response = client.post(
            "/api/v1/auth/change-password",
            headers=auth_headers(sales_user),
            json={"current_password": "test-password-123", "new_password": "brand-new-pass-9"},
        )
        assert response.status_code == 200
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "sales@example.com", "password": "brand-new-pass-9"},
            ).status_code
            == 200
        )

    def test_wrong_current_password_is_refused(self, client, sales_user, auth_headers):
        response = client.post(
            "/api/v1/auth/change-password",
            headers=auth_headers(sales_user),
            json={"current_password": "not-my-password", "new_password": "brand-new-pass-9"},
        )
        assert response.status_code == 401
