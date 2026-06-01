"""
Utility function tests
"""

import pytest
from app.utils.link_generator import generate_invite_code
from app.utils.email_utils import normalize_email, is_duplicate_email, deduplicate_emails_by_key
from app.models.draw import Draw, DrawType, DrawStatus


@pytest.mark.utils
class TestInviteCodeGenerator:
    """Test invite code generation utility"""
    
    def test_generate_invite_code_format(self, test_db):
        """Test that generated invite code has correct format"""
        invite_code = generate_invite_code(test_db)
        
        # Format: word-word-number
        parts = invite_code.split('-')
        assert len(parts) == 3
        assert parts[0].isalpha()  # adjective
        assert parts[1].isalpha()  # noun
        assert parts[2].isdigit()  # number
        assert len(parts[2]) == 3  # 3-digit number
    
    def test_generate_invite_code_uniqueness(self, test_db):
        """Test that generated codes are unique"""
        codes = set()
        
        for _ in range(10):
            code = generate_invite_code(test_db)
            codes.add(code)
            
            # Add to database to test collision detection
            draw = Draw(
                creator_id=1,
                draw_type=DrawType.DYNAMIC.value,
                status=DrawStatus.ACTIVE.value,
                invite_code=code
            )
            test_db.add(draw)
            test_db.commit()
        
        # All codes should be unique
        assert len(codes) == 10
    
    def test_generate_invite_code_collision_handling(self, test_db):
        """Test that collisions are handled correctly"""
        # Pre-populate some codes
        for i in range(3):
            draw = Draw(
                creator_id=1,
                draw_type=DrawType.DYNAMIC.value,
                status=DrawStatus.ACTIVE.value,
                invite_code=f"test-code-{i}"
            )
            test_db.add(draw)
        test_db.commit()
        
        # Generate new code - should not collide
        new_code = generate_invite_code(test_db)
        
        existing = test_db.query(Draw).filter(
            Draw.invite_code == new_code
        ).first()
        
        assert existing is None
    
    def test_generate_invite_code_uses_christmas_words(self, test_db):
        """Test that generated codes use Christmas-themed words"""
        christmas_adjectives = {
            "jolly", "merry", "festive", "bright", "shiny", "sparkly",
            "cheerful", "happy", "cozy", "magical", "snowy", "frosty",
            "gleaming", "twinkling", "radiant", "dazzling", "glowing", "beaming"
        }
        
        christmas_nouns = {
            "reindeer", "snowman", "gift", "star", "bell", "tree",
            "santa", "elf", "candy", "sleigh", "angel", "wreath",
            "snowflake", "gingerbread", "stocking", "ornament", "mistletoe", "carol"
        }
        
        # Generate multiple codes and check if they use expected words
        for _ in range(5):
            code = generate_invite_code(test_db)
            parts = code.split('-')
            
            # At least adjective or noun should be from our lists
            assert parts[0] in christmas_adjectives
            assert parts[1] in christmas_nouns


@pytest.mark.utils
class TestEmailNormalization:
    """Test email normalization utility functions"""
    
    def test_normalize_email_lowercase(self):
        """Test that emails are converted to lowercase"""
        assert normalize_email("User@Example.COM") == "user@example.com"
        assert normalize_email("JOHN.DOE@GMAIL.COM") == "john.doe@gmail.com"
    
    def test_normalize_email_strip_whitespace(self):
        """Test that leading/trailing whitespace is removed"""
        assert normalize_email("  user@example.com  ") == "user@example.com"
        assert normalize_email("\tjohn@doe.com\n") == "john@doe.com"
    
    def test_normalize_email_combined(self):
        """Test both lowercase conversion and whitespace removal"""
        assert normalize_email("  User.Name@Example.COM  ") == "user.name@example.com"
    
    def test_normalize_email_empty(self):
        """Test handling of empty email"""
        assert normalize_email("") == ""
        assert normalize_email(None) == ""
    
    def test_is_duplicate_email_case_insensitive(self):
        """Test duplicate detection is case-insensitive"""
        email_list = ["user@example.com", "john@doe.com"]
        assert is_duplicate_email(email_list, "USER@EXAMPLE.COM") is True
        assert is_duplicate_email(email_list, "JOHN@DOE.COM") is True
        assert is_duplicate_email(email_list, "new@example.com") is False
    
    def test_is_duplicate_email_whitespace_insensitive(self):
        """Test duplicate detection ignores whitespace"""
        email_list = ["user@example.com"]
        assert is_duplicate_email(email_list, "  user@example.com  ") is True
        assert is_duplicate_email(email_list, "  USER@EXAMPLE.COM  ") is True
    
    def test_deduplicate_emails_by_key_case_insensitive(self):
        """Test deduplication with case differences"""
        items = [
            {"email": "User@Example.com", "name": "User1"},
            {"email": "user@example.com", "name": "User2"},
            {"email": "john@doe.com", "name": "John"}
        ]
        result = deduplicate_emails_by_key(items)
        assert len(result) == 2
        assert result[0]["name"] == "User1"
        assert result[1]["name"] == "John"
    
    def test_deduplicate_emails_by_key_whitespace_insensitive(self):
        """Test deduplication with whitespace differences"""
        items = [
            {"email": "user@example.com", "name": "User1"},
            {"email": "  user@example.com  ", "name": "User2"},
            {"email": "john@doe.com", "name": "John"}
        ]
        result = deduplicate_emails_by_key(items)
        assert len(result) == 2
        assert result[0]["name"] == "User1"
    
    def test_deduplicate_emails_by_key_with_objects(self):
        """Test deduplication works with objects having email attribute"""
        class MockParticipant:
            def __init__(self, email, name):
                self.email = email
                self.name = name
        
        items = [
            MockParticipant("User@Example.com", "User1"),
            MockParticipant("user@example.com", "User2"),
            MockParticipant("john@doe.com", "John")
        ]
        result = deduplicate_emails_by_key(items)
        assert len(result) == 2
        assert result[0].name == "User1"

