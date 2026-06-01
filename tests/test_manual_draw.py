"""
Manual draw endpoint tests
"""

import pytest
from app.models.draw import Draw, DrawType, DrawStatus, Language


@pytest.mark.manual_draw
class TestManualDraw:
    """Test manual draw creation endpoint"""
    
    def test_create_manual_draw_authenticated(self, client, auth_headers, test_db):
        """Test creating manual draw with authentication"""
        response = client.post(
            "/api/v1/draws/manual",
            headers=auth_headers,
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"},
                    {"firstName": "Carol", "lastName": "White", "email": "carol@example.com"}
                ]
            }
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert "drawId" in data
        
        # Verify in database
        draw = test_db.query(Draw).filter(Draw.id == data["drawId"]).first()
        assert draw is not None
        assert draw.draw_type == DrawType.MANUAL.value
        assert draw.status == DrawStatus.IN_PROGRESS.value
        assert len(draw.participants) == 3
        assert draw.language == Language.TR.value  # Default language
    
    def test_create_manual_draw_anonymous(self, client, test_db):
        """Test creating manual draw without authentication"""
        response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "participants": [
                    {"firstName": "User1", "lastName": "Test", "email": "user1@test.com"},
                    {"firstName": "User2", "lastName": "Test", "email": "user2@test.com"},
                    {"firstName": "User3", "lastName": "Test", "email": "user3@test.com"}
                ]
            }
        )
        
        assert response.status_code == 201
        data = response.json()
        
        # Verify creator_id is None for anonymous
        draw = test_db.query(Draw).filter(Draw.id == data["drawId"]).first()
        assert draw.creator_id is None
    
    def test_create_manual_draw_min_participants_validation(self, client):
        """Test validation for minimum 3 participants"""
        response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"}
                ]
            }
        )
        
        assert response.status_code == 422
        assert "at least 3" in str(response.json())
    
    def test_create_manual_draw_address_required(self, client):
        """Test address requirement validation"""
        response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": True,
                "phoneNumberRequired": False,
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com", "address": "123 Main St"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"},  # Missing address
                    {"firstName": "Carol", "lastName": "White", "email": "carol@example.com", "address": "789 Oak Ave"}
                ]
            }
        )
        
        assert response.status_code == 422
        assert "address is required" in str(response.json()).lower()
    
    def test_create_manual_draw_phone_required(self, client):
        """Test phone requirement validation"""
        response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": False,
                "phoneNumberRequired": True,
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com", "phone": "+1234567890"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com", "phone": "+9876543210"},
                    {"firstName": "Carol", "lastName": "White", "email": "carol@example.com"}  # Missing phone
                ]
            }
        )
        
        assert response.status_code == 422
        assert "phone is required" in str(response.json()).lower()
    
    def test_create_manual_draw_whitespace_address(self, client):
        """Test that whitespace-only address is rejected"""
        response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": True,
                "phoneNumberRequired": False,
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com", "address": "Valid Address"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com", "address": "   "},
                    {"firstName": "Carol", "lastName": "White", "email": "carol@example.com", "address": "Another Valid"}
                ]
            }
        )
        
        assert response.status_code == 422
    
    def test_create_manual_draw_invalid_email(self, client):
        """Test validation with invalid email"""
        response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "invalid-email"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"},
                    {"firstName": "Carol", "lastName": "White", "email": "carol@example.com"}
                ]
            }
        )
        
        assert response.status_code == 422
    
    def test_create_manual_draw_with_language_tr(self, client, auth_headers, test_db):
        """Test creating manual draw with TR language"""
        response = client.post(
            "/api/v1/draws/manual",
            headers=auth_headers,
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "language": "TR",
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"},
                    {"firstName": "Carol", "lastName": "White", "email": "carol@example.com"}
                ]
            }
        )
        
        assert response.status_code == 201
        draw = test_db.query(Draw).filter(Draw.id == response.json()["drawId"]).first()
        assert draw.language == Language.TR.value
    
    def test_create_manual_draw_with_language_en(self, client, auth_headers, test_db):
        """Test creating manual draw with EN language"""
        response = client.post(
            "/api/v1/draws/manual",
            headers=auth_headers,
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "language": "EN",
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"},
                    {"firstName": "Carol", "lastName": "White", "email": "carol@example.com"}
                ]
            }
        )
        
        assert response.status_code == 201
        draw = test_db.query(Draw).filter(Draw.id == response.json()["drawId"]).first()
        assert draw.language == Language.EN.value
    
    def test_create_manual_draw_invalid_language(self, client):
        """Test validation with invalid language"""
        response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "language": "FR",
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"},
                    {"firstName": "Carol", "lastName": "White", "email": "carol@example.com"}
                ]
            }
        )
        
        assert response.status_code == 422
        assert "language must be either 'TR' or 'EN'" in str(response.json())
    
    def test_create_manual_draw_duplicate_email_rejected(self, client):
        """Test that duplicate emails are rejected in manual draw creation with 409"""
        response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"},
                    {"firstName": "Carol", "lastName": "White", "email": "alice@example.com"}  # Duplicate
                ]
            }
        )
        
        assert response.status_code == 409
        assert "already registered" in response.json()["detail"].lower()
        assert "alice@example.com" in response.json()["detail"]
    
    def test_create_manual_draw_case_insensitive_duplicate_email_rejected(self, client):
        """Test that case-insensitive duplicate emails are rejected with 409"""
        response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "alice@example.com"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"},
                    {"firstName": "Carol", "lastName": "White", "email": "ALICE@EXAMPLE.COM"}  # Case difference
                ]
            }
        )
        
        assert response.status_code == 409
        assert "already registered" in response.json()["detail"].lower()
        assert "alice@example.com" in response.json()["detail"]
    
    def test_create_manual_draw_email_normalized(self, client, test_db):
        """Test that emails are normalized (lowercase, stripped) in the database"""
        response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "  Alice@Example.COM  "},
                    {"firstName": "Bob", "lastName": "Jones", "email": "  BOB@EXAMPLE.COM"},
                    {"firstName": "Carol", "lastName": "White", "email": "carol@example.com  "}
                ]
            }
        )
        
        assert response.status_code == 201
        draw_id = response.json()["drawId"]
        
        draw = test_db.query(Draw).filter(Draw.id == draw_id).first()
        emails = [p.email for p in draw.participants]
        
        assert "alice@example.com" in emails
        assert "bob@example.com" in emails
        assert "carol@example.com" in emails
        # Verify no uppercase or whitespace remains
        for email in emails:
            assert email == email.strip().lower()
    
    def test_create_and_join_draw_same_error_format(self, client, auth_headers):
        """Test that duplicate email errors have consistent format across create and join endpoints"""
        # Test manual draw creation duplicate error
        create_response = client.post(
            "/api/v1/draws/manual",
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "participants": [
                    {"firstName": "Alice", "lastName": "Smith", "email": "test@example.com"},
                    {"firstName": "Bob", "lastName": "Jones", "email": "bob@example.com"},
                    {"firstName": "Carol", "lastName": "White", "email": "test@example.com"}
                ]
            }
        )
        
        assert create_response.status_code == 409
        create_detail = create_response.json()["detail"]
        assert "already registered" in create_detail.lower()
        assert "test@example.com" in create_detail
        
        # Test dynamic draw join duplicate error
        dynamic_response = client.post(
            "/api/v1/draws/dynamic",
            headers=auth_headers,
            json={
                "addressRequired": False,
                "phoneNumberRequired": False,
                "participants": [{
                    "firstName": "Org",
                    "lastName": "Test",
                    "email": "org@test.com"
                }]
            }
        )
        
        invite_code = dynamic_response.json()["inviteCode"]
        
        # First join
        client.post(
            f"/api/v1/draws/join/{invite_code}",
            json={
                "firstName": "Test",
                "lastName": "User",
                "email": "test@example.com"
            }
        )
        
        # Duplicate join
        join_response = client.post(
            f"/api/v1/draws/join/{invite_code}",
            json={
                "firstName": "Test2",
                "lastName": "User2",
                "email": "TEST@EXAMPLE.COM"
            }
        )
        
        assert join_response.status_code == 409
        join_detail = join_response.json()["detail"]
        assert "already registered" in join_detail.lower()
        assert "test@example.com" in join_detail
        
        # Verify consistent error format
        assert create_response.status_code == join_response.status_code
        assert "already registered" in create_detail.lower()
        assert "already registered" in join_detail.lower()

