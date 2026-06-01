"""
Utility function tests
"""

import pytest
from unittest.mock import patch
from app.utils.link_generator import generate_invite_code, build_invite_link
from app.services.draw_service import DrawService
from app.core.exceptions import InviteCodeGenerationError, DrawServiceException
from app.models.draw import Draw, DrawType, DrawStatus, Participant


@pytest.mark.utils
class TestInviteCodeGenerator:
    """Test invite code generation utility"""
    
    def test_generate_invite_code_format(self):
        """Test that generated invite code has correct format"""
        invite_code = generate_invite_code()
        
        # Format: word-word-number
        parts = invite_code.split('-')
        assert len(parts) == 3
        assert parts[0].isalpha()  # adjective
        assert parts[1].isalpha()  # noun
        assert parts[2].isdigit()  # number
        assert len(parts[2]) == 3  # 3-digit number
    
    def test_generate_invite_code_uses_christmas_words(self):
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
            code = generate_invite_code()
            parts = code.split('-')
            
            # At least adjective or noun should be from our lists
            assert parts[0] in christmas_adjectives
            assert parts[1] in christmas_nouns


@pytest.mark.utils
class TestBuildInviteLink:
    """Test invite link construction"""
    
    def test_build_invite_link_format(self):
        """Test that built invite link has correct URL format"""
        code = "jolly-reindeer-742"
        link = build_invite_link(code)
        
        assert code in link
        assert link.endswith(f"/join/{code}")
    
    def test_build_invite_link_uses_frontend_url(self):
        """Test that invite link uses configured frontend URL"""
        code = "merry-snowman-123"
        link = build_invite_link(code)
        
        assert link.startswith("http")
        assert f"/join/{code}" in link
    
    def test_build_invite_link_different_codes(self):
        """Test that different codes produce different links"""
        code1 = "jolly-reindeer-742"
        code2 = "happy-elf-555"
        
        link1 = build_invite_link(code1)
        link2 = build_invite_link(code2)
        
        assert link1 != link2
        assert code1 in link1
        assert code2 in link2
    
    def test_build_invite_link_with_custom_frontend(self):
        """Test that invite link respects custom frontend URL"""
        with patch('app.config.settings.settings') as mock_settings:
            mock_settings.frontend_url = "https://santa.example.com"
            code = "frosty-snowflake-999"
            link = build_invite_link(code)
            
            assert link == f"https://santa.example.com/join/{code}"


@pytest.mark.utils
class TestDynamicDrawCreation:
    """Test dynamic draw creation with invite code conflict handling"""
    
    def test_create_dynamic_draw_success(self, test_db):
        """Test successful dynamic draw creation"""
        service = DrawService(test_db)
        
        draw = service.create_dynamic_draw(
            creator_id=1,
            require_address=False,
            require_phone=False,
            language="EN",
            draw_date=None,
            organizer_first_name="Test",
            organizer_last_name="User",
            organizer_email="test@example.com",
            organizer_address=None,
            organizer_phone=None
        )
        
        assert draw.id is not None
        assert draw.invite_code is not None
        assert draw.draw_type == DrawType.DYNAMIC.value
        assert draw.status == DrawStatus.ACTIVE.value
        
        participant = test_db.query(Participant).filter(
            Participant.draw_id == draw.id
        ).first()
        assert participant is not None
        assert participant.email == "test@example.com"
    
    def test_create_dynamic_draw_invite_code_uniqueness(self, test_db):
        """Test that multiple draws get unique invite codes"""
        service = DrawService(test_db)
        invite_codes = set()
        
        for i in range(5):
            draw = service.create_dynamic_draw(
                creator_id=1,
                require_address=False,
                require_phone=False,
                language="EN",
                draw_date=None,
                organizer_first_name="Test",
                organizer_last_name=f"User{i}",
                organizer_email=f"test{i}@example.com",
                organizer_address=None,
                organizer_phone=None
            )
            invite_codes.add(draw.invite_code)
        
        assert len(invite_codes) == 5
    
    def test_create_dynamic_draw_invite_code_collision_retry(self, test_db):
        """Test that invite code collisions trigger retries and DB field matches returned code"""
        service = DrawService(test_db)
        
        with patch('app.services.draw_service.generate_invite_code') as mock_generate:
            fixed_code = "collision-test-123"
            new_code = "new-unique-456"
            mock_generate.side_effect = [fixed_code, fixed_code, new_code]
            
            test_draw = Draw(
                creator_id=999,
                draw_type=DrawType.DYNAMIC.value,
                status=DrawStatus.ACTIVE.value,
                invite_code=fixed_code
            )
            test_db.add(test_draw)
            test_db.commit()
            
            draw = service.create_dynamic_draw(
                creator_id=1,
                require_address=False,
                require_phone=False,
                language="EN",
                draw_date=None,
                organizer_first_name="Test",
                organizer_last_name="User",
                organizer_email="test@example.com",
                organizer_address=None,
                organizer_phone=None,
                max_invite_code_retries=5
            )
            
            assert draw.invite_code == new_code
            
            db_draw = test_db.query(Draw).filter(Draw.id == draw.id).first()
            assert db_draw.invite_code == new_code
            assert db_draw.invite_code == draw.invite_code
            
            link = build_invite_link(draw.invite_code)
            assert new_code in link
            assert link.endswith(f"/join/{new_code}")
            
            assert mock_generate.call_count >= 2
    
    def test_create_dynamic_draw_max_retries_exceeded(self, test_db):
        """Test that InviteCodeGenerationError is raised when retries are exhausted"""
        service = DrawService(test_db)
        
        with patch('app.services.draw_service.generate_invite_code') as mock_generate:
            fixed_code = "always-collide-123"
            mock_generate.return_value = fixed_code
            
            test_draw = Draw(
                creator_id=999,
                draw_type=DrawType.DYNAMIC.value,
                status=DrawStatus.ACTIVE.value,
                invite_code=fixed_code
            )
            test_db.add(test_draw)
            test_db.commit()
            
            with pytest.raises(InviteCodeGenerationError):
                service.create_dynamic_draw(
                    creator_id=1,
                    require_address=False,
                    require_phone=False,
                    language="EN",
                    draw_date=None,
                    organizer_first_name="Test",
                    organizer_last_name="User",
                    organizer_email="test@example.com",
                    organizer_address=None,
                    organizer_phone=None,
                    max_invite_code_retries=3
                )
            
            assert mock_generate.call_count == 3
    
    def test_create_dynamic_draw_code_link_db_consistency(self, test_db):
        """Test that invite_code, invite_link, and DB field are always consistent"""
        service = DrawService(test_db)
        
        with patch('app.services.draw_service.generate_invite_code') as mock_generate:
            colliding_code = "taken-code-111"
            final_code = "fresh-code-222"
            mock_generate.side_effect = [colliding_code, final_code]
            
            existing_draw = Draw(
                creator_id=999,
                draw_type=DrawType.DYNAMIC.value,
                status=DrawStatus.ACTIVE.value,
                invite_code=colliding_code
            )
            test_db.add(existing_draw)
            test_db.commit()
            
            draw = service.create_dynamic_draw(
                creator_id=1,
                require_address=False,
                require_phone=False,
                language="EN",
                draw_date=None,
                organizer_first_name="Test",
                organizer_last_name="User",
                organizer_email="test@example.com",
                organizer_address=None,
                organizer_phone=None,
                max_invite_code_retries=5
            )
            
            persisted_code = draw.invite_code
            
            db_draw = test_db.query(Draw).filter(Draw.id == draw.id).first()
            assert db_draw.invite_code == persisted_code
            assert db_draw.invite_code == final_code
            assert persisted_code != colliding_code
            
            link = build_invite_link(persisted_code)
            assert link.endswith(f"/join/{final_code}")
            assert colliding_code not in link
    
    def test_create_dynamic_draw_no_stale_objects_after_collision_retry(self, test_db):
        """Test that session is clean after collision retry - no stale Draw or Participant objects"""
        service = DrawService(test_db)
        
        with patch('app.services.draw_service.generate_invite_code') as mock_generate:
            colliding_code = "stale-code-111"
            final_code = "clean-code-222"
            mock_generate.side_effect = [colliding_code, final_code]
            
            existing_draw = Draw(
                creator_id=999,
                draw_type=DrawType.DYNAMIC.value,
                status=DrawStatus.ACTIVE.value,
                invite_code=colliding_code
            )
            test_db.add(existing_draw)
            test_db.commit()
            
            draw = service.create_dynamic_draw(
                creator_id=1,
                require_address=False,
                require_phone=False,
                language="EN",
                draw_date=None,
                organizer_first_name="Test",
                organizer_last_name="User",
                organizer_email="test@example.com",
                organizer_address=None,
                organizer_phone=None,
                max_invite_code_retries=5
            )
            
            all_draws = test_db.query(Draw).all()
            assert len(all_draws) == 2
            assert all(d.invite_code in (colliding_code, final_code) for d in all_draws)
            
            participants = test_db.query(Participant).filter(
                Participant.draw_id == draw.id
            ).all()
            assert len(participants) == 1
            assert participants[0].email == "test@example.com"
            
            stale_draws = test_db.query(Draw).filter(
                Draw.invite_code == colliding_code,
                Draw.creator_id == 1
            ).all()
            assert len(stale_draws) == 0
    
    def test_create_dynamic_draw_session_clean_after_max_retries(self, test_db):
        """Test that session is clean after all retries are exhausted"""
        service = DrawService(test_db)
        
        with patch('app.services.draw_service.generate_invite_code') as mock_generate:
            fixed_code = "exhaust-code-123"
            mock_generate.return_value = fixed_code
            
            existing_draw = Draw(
                creator_id=999,
                draw_type=DrawType.DYNAMIC.value,
                status=DrawStatus.ACTIVE.value,
                invite_code=fixed_code
            )
            test_db.add(existing_draw)
            test_db.commit()
            
            draws_before = test_db.query(Draw).count()
            participants_before = test_db.query(Participant).count()
            
            with pytest.raises(InviteCodeGenerationError):
                service.create_dynamic_draw(
                    creator_id=1,
                    require_address=False,
                    require_phone=False,
                    language="EN",
                    draw_date=None,
                    organizer_first_name="Test",
                    organizer_last_name="User",
                    organizer_email="test@example.com",
                    organizer_address=None,
                    organizer_phone=None,
                    max_invite_code_retries=3
                )
            
            draws_after = test_db.query(Draw).count()
            participants_after = test_db.query(Participant).count()
            
            assert draws_after == draws_before
            assert participants_after == participants_before
    
    def test_create_dynamic_draw_no_stale_objects_in_session_identity_map(self, test_db):
        """Test that failed Draw/Participant objects are expunged from session identity map"""
        from sqlalchemy import inspect
        service = DrawService(test_db)
        
        with patch('app.services.draw_service.generate_invite_code') as mock_generate:
            colliding_code = "identity-code-111"
            final_code = "identity-code-222"
            mock_generate.side_effect = [colliding_code, final_code]
            
            existing_draw = Draw(
                creator_id=999,
                draw_type=DrawType.DYNAMIC.value,
                status=DrawStatus.ACTIVE.value,
                invite_code=colliding_code
            )
            test_db.add(existing_draw)
            test_db.commit()
            
            draw = service.create_dynamic_draw(
                creator_id=1,
                require_address=False,
                require_phone=False,
                language="EN",
                draw_date=None,
                organizer_first_name="Test",
                organizer_last_name="User",
                organizer_email="test@example.com",
                organizer_address=None,
                organizer_phone=None,
                max_invite_code_retries=5
            )
            
            assert draw.invite_code == final_code
            
            identity_map_draws = [
                obj for obj in test_db
                if isinstance(obj, Draw) and obj.invite_code == colliding_code and obj.creator_id == 1
            ]
            assert len(identity_map_draws) == 0
            
            identity_map_participants = [
                obj for obj in test_db
                if isinstance(obj, Participant) and obj.email == "test@example.com" and obj.draw_id != draw.id
            ]
            assert len(identity_map_participants) == 0


@pytest.mark.utils
class TestIntegrityErrorClassification:
    """Test that different IntegrityError types are correctly classified"""
    
    def test_invite_code_integrity_error_triggers_retry(self, test_db):
        """Test that invite_code unique constraint error triggers retry"""
        from sqlalchemy.exc import IntegrityError
        service = DrawService(test_db)
        
        with patch.object(test_db, 'commit') as mock_commit:
            first_error = IntegrityError(
                statement="INSERT INTO draws ...",
                params={},
                orig=Exception("duplicate key value violates unique constraint \"draws_invite_code_key\"")
            )
            mock_commit.side_effect = [first_error, None]
            
            draw = service.create_dynamic_draw(
                creator_id=1,
                require_address=False,
                require_phone=False,
                language="EN",
                draw_date=None,
                organizer_first_name="Test",
                organizer_last_name="User",
                organizer_email="test@example.com",
                organizer_address=None,
                organizer_phone=None,
                max_invite_code_retries=3
            )
            
            assert draw.id is not None
            assert mock_commit.call_count == 2
    
    def test_participant_integrity_error_raises_participant_constraint_error(self, test_db):
        """Test that participant constraint error raises ParticipantConstraintError"""
        from app.core.exceptions import ParticipantConstraintError
        from sqlalchemy.exc import IntegrityError
        
        service = DrawService(test_db)
        
        with patch.object(test_db, 'commit') as mock_commit:
            mock_commit.side_effect = IntegrityError(
                statement="INSERT INTO participants ...",
                params={},
                orig=Exception("duplicate key value violates unique constraint \"participants_pkey\"")
            )
            
            with pytest.raises(ParticipantConstraintError):
                service.create_dynamic_draw(
                    creator_id=1,
                    require_address=False,
                    require_phone=False,
                    language="EN",
                    draw_date=None,
                    organizer_first_name="Test",
                    organizer_last_name="User",
                    organizer_email="test@example.com",
                    organizer_address=None,
                    organizer_phone=None
                )
    
    def test_email_integrity_error_raises_participant_constraint_error(self, test_db):
        """Test that email-related constraint error raises ParticipantConstraintError"""
        from app.core.exceptions import ParticipantConstraintError
        from sqlalchemy.exc import IntegrityError
        
        service = DrawService(test_db)
        
        with patch.object(test_db, 'commit') as mock_commit:
            mock_commit.side_effect = IntegrityError(
                statement="INSERT INTO participants ...",
                params={},
                orig=Exception("duplicate key value violates unique constraint \"participants_email_key\"")
            )
            
            with pytest.raises(ParticipantConstraintError) as exc_info:
                service.create_dynamic_draw(
                    creator_id=1,
                    require_address=False,
                    require_phone=False,
                    language="EN",
                    draw_date=None,
                    organizer_first_name="Test",
                    organizer_last_name="User",
                    organizer_email="test@example.com",
                    organizer_address=None,
                    organizer_phone=None
                )
            
            assert "Participant information conflicts" in str(exc_info.value)
    
    def test_unknown_integrity_error_raises_database_constraint_error(self, test_db):
        """Test that unknown constraint error raises DatabaseConstraintError"""
        from app.core.exceptions import DatabaseConstraintError
        from sqlalchemy.exc import IntegrityError
        
        service = DrawService(test_db)
        
        with patch.object(test_db, 'commit') as mock_commit:
            mock_commit.side_effect = IntegrityError(
                statement="INSERT INTO ...",
                params={},
                orig=Exception("some unknown constraint violation")
            )
            
            with pytest.raises(DatabaseConstraintError):
                service.create_dynamic_draw(
                    creator_id=1,
                    require_address=False,
                    require_phone=False,
                    language="EN",
                    draw_date=None,
                    organizer_first_name="Test",
                    organizer_last_name="User",
                    organizer_email="test@example.com",
                    organizer_address=None,
                    organizer_phone=None
                )
    
    def test_error_classification_keywords(self):
        """Test that error classification patterns match expected constraints"""
        invite_code_errors = [
            'duplicate key value violates unique constraint "draws_invite_code_key"',
            'duplicate key value violates unique constraint "idx_draws_invite_code"',
            'ERROR:  duplicate key value violates unique constraint "draws_invite_code_key" in table "draws" column "invite_code"',
        ]
        
        participant_errors = [
            'duplicate key value violates unique constraint "participants_pkey"',
            'duplicate key value violates unique constraint "participants_email_key"',
            'duplicate key value violates unique constraint "participants_draw_id_email_key"',
        ]
        
        non_participant_errors_with_email = [
            'duplicate key value violates unique constraint "users_email_key"',
            'ERROR:  invalid input syntax for type email',
            'column "email" does not exist',
        ]
        
        for error in invite_code_errors:
            error_lower = error.lower()
            is_invite = (
                'draws_invite_code_key' in error_lower or
                'idx_draws_invite_code' in error_lower or
                ('draws' in error_lower and 'invite_code' in error_lower)
            )
            assert is_invite, f"Should be classified as invite_code conflict: {error}"
        
        for error in participant_errors:
            error_lower = error.lower()
            is_participant = (
                'participants_' in error_lower and (
                    '_key"' in error_lower or
                    '_key\'' in error_lower or
                    'pkey' in error_lower
                )
            )
            assert is_participant, f"Should be classified as participant conflict: {error}"
        
        for error in non_participant_errors_with_email:
            error_lower = error.lower()
            is_participant = (
                'participants_' in error_lower and (
                    '_key"' in error_lower or
                    '_key\'' in error_lower or
                    'pkey' in error_lower
                )
            )
            assert not is_participant, f"Should NOT be classified as participant conflict: {error}"
    
    def test_email_keyword_does_not_cause_false_positive(self, test_db):
        """Test that email keyword in non-participant errors does not cause false positive"""
        from app.core.exceptions import DatabaseConstraintError
        from sqlalchemy.exc import IntegrityError
        
        service = DrawService(test_db)
        
        with patch.object(test_db, 'commit') as mock_commit:
            mock_commit.side_effect = IntegrityError(
                statement="INSERT INTO users ...",
                params={},
                orig=Exception("duplicate key value violates unique constraint \"users_email_key\"")
            )
            
            with pytest.raises(DatabaseConstraintError):
                service.create_dynamic_draw(
                    creator_id=1,
                    require_address=False,
                    require_phone=False,
                    language="EN",
                    draw_date=None,
                    organizer_first_name="Test",
                    organizer_last_name="User",
                    organizer_email="test@example.com",
                    organizer_address=None,
                    organizer_phone=None
                )
    
    def test_invite_code_constraint_with_table_name(self, test_db):
        """Test that draws.invite_code pattern is correctly identified"""
        from sqlalchemy.exc import IntegrityError
        service = DrawService(test_db)
        
        with patch.object(test_db, 'commit') as mock_commit:
            first_error = IntegrityError(
                statement="INSERT INTO draws ...",
                params={},
                orig=Exception("duplicate key value in draws table invite_code column")
            )
            mock_commit.side_effect = [first_error, None]
            
            draw = service.create_dynamic_draw(
                creator_id=1,
                require_address=False,
                require_phone=False,
                language="EN",
                draw_date=None,
                organizer_first_name="Test",
                organizer_last_name="User",
                organizer_email="test@example.com",
                organizer_address=None,
                organizer_phone=None,
                max_invite_code_retries=3
            )
            
            assert draw.id is not None
            assert mock_commit.call_count == 2

