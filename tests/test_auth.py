"""
Authentication endpoint tests
"""

import pytest
from app.core.security import create_access_token, create_refresh_token, create_reset_token


@pytest.mark.auth
class TestRegister:
    """Test user registration endpoint"""
    
    def test_register_success(self, client):
        """Test successful user registration"""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "newuser@example.com",
                "password": "NewPassword123!"
            }
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["access_token"] is not None
        assert data["refresh_token"] is not None
        assert data["token_type"] == "bearer"
        assert data["user"]["email"] == "newuser@example.com"
        assert data["user"]["id"] is not None
    
    def test_register_duplicate_email(self, client, test_user):
        """Test registration with duplicate email"""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": test_user.email,
                "password": "AnotherPassword123!"
            }
        )
        
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"].lower()
    
    def test_register_invalid_email(self, client):
        """Test registration with invalid email format"""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "invalid-email",
                "password": "Password123!"
            }
        )
        
        assert response.status_code == 422
    
    def test_register_missing_password(self, client):
        """Test registration without password"""
        response = client.post(
            "/api/v1/auth/register",
            json={"email": "test@example.com"}
        )
        
        assert response.status_code == 422


@pytest.mark.auth
class TestLogin:
    """Test user login endpoint"""
    
    def test_login_success(self, client, test_user):
        """Test successful login"""
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "TestPassword123!"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["access_token"] is not None
        assert data["refresh_token"] is not None
        assert data["token_type"] == "bearer"
        assert data["user"]["email"] == test_user.email
    
    def test_login_wrong_password(self, client, test_user):
        """Test login with wrong password"""
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "WrongPassword123!"
            }
        )
        
        assert response.status_code == 401
        assert "incorrect" in response.json()["detail"].lower()
    
    def test_login_nonexistent_user(self, client):
        """Test login with non-existent email"""
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "nonexistent@example.com",
                "password": "Password123!"
            }
        )
        
        assert response.status_code == 401
    
    def test_login_invalid_email_format(self, client):
        """Test login with invalid email format"""
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "invalid-email",
                "password": "Password123!"
            }
        )
        
        assert response.status_code == 422


@pytest.mark.auth
class TestRefreshToken:
    """Test refresh token endpoint"""
    
    def test_refresh_token_success(self, client, test_user, test_db):
        """Test successful token refresh"""
        # First login to get refresh token
        login_response = client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "TestPassword123!"
            }
        )
        
        assert login_response.status_code == 200
        refresh_token = login_response.json()["refresh_token"]
        
        # Refresh token
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["access_token"] is not None
        assert data["refresh_token"] is not None
        assert data["token_type"] == "bearer"
        assert data["user"]["email"] == test_user.email
        
        # Verify tokens are valid (can be used)
        # Note: Tokens might be the same if generated in the same second,
        # but the important thing is that refresh endpoint works correctly
        assert len(data["access_token"]) > 0
        assert len(data["refresh_token"]) > 0
    
    def test_refresh_token_invalid(self, client):
        """Test refresh with invalid token"""
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid-token"}
        )
        
        assert response.status_code == 401
        assert "invalid" in response.json()["detail"].lower()
    
    def test_refresh_token_missing(self, client):
        """Test refresh without token"""
        response = client.post(
            "/api/v1/auth/refresh",
            json={}
        )
        
        assert response.status_code == 422


@pytest.mark.auth
class TestTokenTypeIsolation:
    """Test that access, refresh, and reset tokens are strictly isolated"""

    def test_reset_token_rejected_as_bearer(self, client, test_user):
        """Reset token must not be accepted by authenticated endpoints"""
        reset_token = create_reset_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/draws/dynamic",
            json={
                "participants": [{"firstName": "Test", "lastName": "User", "email": test_user.email}],
                "language": "en"
            },
            headers={"Authorization": f"Bearer {reset_token}"}
        )
        assert response.status_code == 401

    def test_refresh_token_rejected_as_bearer(self, client, test_user):
        """Refresh token must not be accepted by authenticated endpoints"""
        refresh_token = create_refresh_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/draws/dynamic",
            json={
                "participants": [{"firstName": "Test", "lastName": "User", "email": test_user.email}],
                "language": "en"
            },
            headers={"Authorization": f"Bearer {refresh_token}"}
        )
        assert response.status_code == 401

    def test_access_token_rejected_at_reset_password(self, client, test_user):
        """Access token must not be accepted by the reset-password endpoint"""
        access_token = create_access_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": access_token, "new_password": "NewPassword123!"}
        )
        assert response.status_code == 400

    def test_refresh_token_rejected_at_reset_password(self, client, test_user):
        """Refresh token must not be accepted by the reset-password endpoint"""
        refresh_token = create_refresh_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": refresh_token, "new_password": "NewPassword123!"}
        )
        assert response.status_code == 400

    def test_access_token_rejected_at_refresh(self, client, test_user):
        """Access token must not be accepted by the refresh endpoint"""
        access_token = create_access_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": access_token}
        )
        assert response.status_code == 401

    def test_reset_token_rejected_at_refresh(self, client, test_user):
        """Reset token must not be accepted by the refresh endpoint"""
        reset_token = create_reset_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": reset_token}
        )
        assert response.status_code == 401

    def test_reset_token_works_at_reset_password(self, client, test_user):
        """Reset token should be accepted by the reset-password endpoint"""
        reset_token = create_reset_token(data={"sub": test_user.email, "pwd_v": test_user.password_version})
        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "NewPassword456!"}
        )
        assert response.status_code == 200

    def test_access_token_works_as_bearer(self, client, test_user):
        """Access token should be accepted by authenticated endpoints"""
        access_token = create_access_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/draws/dynamic",
            json={
                "participants": [{"firstName": "Test", "lastName": "User", "email": test_user.email}],
                "language": "en"
            },
            headers={"Authorization": f"Bearer {access_token}"}
        )
        assert response.status_code == 201


@pytest.mark.auth
class TestOptionalAuthTokenIsolation:
    """Test that get_current_user_optional properly distinguishes token types"""

    def _valid_manual_draw_payload(self):
        """Helper to create a valid manual draw request body"""
        return {
            "participants": [
                {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com"},
                {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"},
                {"firstName": "Charlie", "lastName": "Brown", "email": "charlie@example.com"}
            ],
            "language": "en"
        }

    def test_no_token_allowed_as_anonymous(self, client):
        """Optional auth endpoint should allow anonymous requests without a token"""
        response = client.post(
            "/api/v1/draws/manual",
            json=self._valid_manual_draw_payload()
        )
        assert response.status_code != 401

    def test_invalid_signature_token_rejected_with_401(self, client):
        """Optional auth endpoint should reject tokens with invalid signature (401, not anonymous)"""
        response = client.post(
            "/api/v1/draws/manual",
            json=self._valid_manual_draw_payload(),
            headers={"Authorization": "Bearer invalid-token-string"}
        )
        assert response.status_code == 401

    def test_reset_token_rejected_at_optional_auth(self, client, test_user):
        """Reset token must not be accepted by optional auth endpoints (should get 401)"""
        reset_token = create_reset_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/draws/manual",
            json=self._valid_manual_draw_payload(),
            headers={"Authorization": f"Bearer {reset_token}"}
        )
        assert response.status_code == 401

    def test_refresh_token_rejected_at_optional_auth(self, client, test_user):
        """Refresh token must not be accepted by optional auth endpoints (should get 401)"""
        refresh_token = create_refresh_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/draws/manual",
            json=self._valid_manual_draw_payload(),
            headers={"Authorization": f"Bearer {refresh_token}"}
        )
        assert response.status_code == 401

    def test_access_token_accepted_at_optional_auth(self, client, test_user):
        """Valid access token should be accepted by optional auth endpoints"""
        access_token = create_access_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/draws/manual",
            json=self._valid_manual_draw_payload(),
            headers={"Authorization": f"Bearer {access_token}"}
        )
        assert response.status_code != 401


@pytest.mark.auth
class TestResetTokenOneTimeUse:
    """Test that reset tokens can only be used once"""

    def test_reset_token_single_use(self, client, test_user):
        """After a successful password reset, the same reset token must not work again"""
        reset_token = create_reset_token(
            data={"sub": test_user.email, "pwd_v": test_user.password_version}
        )

        response1 = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "NewPassword456!"}
        )
        assert response1.status_code == 200

        response2 = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "AnotherPassword789!"}
        )
        assert response2.status_code == 400
        assert "invalid or expired" in response2.json()["detail"].lower()

    def test_reset_token_without_pwd_v_rejected(self, client, test_user):
        """Reset token missing pwd_v claim must be rejected"""
        reset_token = create_reset_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "NewPassword456!"}
        )
        assert response.status_code == 400

    def test_reset_token_with_wrong_pwd_v_rejected(self, client, test_user):
        """Reset token with mismatched pwd_v must be rejected"""
        reset_token = create_reset_token(
            data={"sub": test_user.email, "pwd_v": test_user.password_version + 999}
        )
        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "NewPassword456!"}
        )
        assert response.status_code == 400

    def test_new_reset_token_works_after_password_change(self, client, test_user, test_db):
        """A freshly issued reset token should work after password has been changed"""
        reset_token_v0 = create_reset_token(
            data={"sub": test_user.email, "pwd_v": test_user.password_version}
        )
        response1 = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token_v0, "new_password": "NewPassword456!"}
        )
        assert response1.status_code == 200

        test_db.refresh(test_user)

        reset_token_v1 = create_reset_token(
            data={"sub": test_user.email, "pwd_v": test_user.password_version}
        )
        response2 = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token_v1, "new_password": "AnotherPassword789!"}
        )
        assert response2.status_code == 200


@pytest.mark.auth
class TestRefreshTokenInvalidationOnPasswordReset:
    """Test that old refresh tokens are invalidated after password reset"""

    def test_old_refresh_token_rejected_after_password_reset(self, client, test_user, test_db):
        """After password reset, the refresh token obtained before reset must be rejected"""
        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": test_user.email, "password": "TestPassword123!"}
        )
        assert login_response.status_code == 200
        old_refresh_token = login_response.json()["refresh_token"]

        reset_token = create_reset_token(
            data={"sub": test_user.email, "pwd_v": test_user.password_version}
        )
        reset_response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "NewPassword456!"}
        )
        assert reset_response.status_code == 200

        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh_token}
        )
        assert response.status_code == 401
        assert "invalid" in response.json()["detail"].lower()

    def test_new_refresh_token_works_after_password_reset(self, client, test_user, test_db):
        """After password reset, a new login should produce a working refresh token"""
        reset_token = create_reset_token(
            data={"sub": test_user.email, "pwd_v": test_user.password_version}
        )
        reset_response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "NewPassword456!"}
        )
        assert reset_response.status_code == 200

        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": test_user.email, "password": "NewPassword456!"}
        )
        assert login_response.status_code == 200
        new_refresh_token = login_response.json()["refresh_token"]

        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": new_refresh_token}
        )
        assert response.status_code == 200

    def test_refresh_token_without_pwd_v_rejected(self, client, test_user):
        """Refresh token missing pwd_v claim must be rejected at /refresh"""
        refresh_token = create_refresh_token(data={"sub": test_user.email})
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token}
        )
        assert response.status_code == 401

