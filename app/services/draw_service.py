"""
Draw Service Module

Secret Santa draw algorithm implementation.
"""

import logging
import random
from typing import List, Dict, Optional
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.draw import Draw, Participant, DrawResult, DrawStatus, DrawType
from app.core.exceptions import (
    DrawServiceException,
    InsufficientParticipantsError,
    DrawAlreadyCompletedError,
    DrawNotFoundError,
    InviteCodeGenerationError,
    ParticipantConstraintError,
    DatabaseConstraintError
)
from app.utils.link_generator import generate_invite_code


logger = logging.getLogger(__name__)


class DrawService:
    """
    Secret Santa draw service
    
    Performs random matching between participants ensuring:
    - Nobody is matched with themselves (derangement algorithm)
    - Each participant gives to exactly one person
    - Each participant receives from exactly one person
    """
    
    MAX_DERANGEMENT_ATTEMPTS = 100
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_dynamic_draw(
        self,
        creator_id: int,
        require_address: bool,
        require_phone: bool,
        language: str,
        draw_date,
        organizer_first_name: str,
        organizer_last_name: str,
        organizer_email: str,
        organizer_address: Optional[str],
        organizer_phone: Optional[str],
        max_invite_code_retries: int = 10
    ) -> Draw:
        """
        Create a dynamic draw with reliable invite code generation.
        
        Handles invite code uniqueness through database constraint conflicts with automatic retries.
        
        Args:
            creator_id: ID of the user creating the draw
            require_address: Whether address is required for participants
            require_phone: Whether phone number is required for participants
            language: Language code (TR or EN)
            draw_date: Scheduled draw date (can be None for manual execution
            organizer_first_name: First name of the organizer
            organizer_last_name: Last name of the organizer
            organizer_email: Email of the organizer
            organizer_address: Address of the organizer
            organizer_phone: Phone number of the organizer
            max_invite_code_retries: Maximum number of retries for invite code generation
            
        Returns:
            Created Draw object
            
        Raises:
            InviteCodeGenerationError: If unable to generate unique invite code
        """
        new_draw = None
        organizer_participant = None
        
        for attempt in range(max_invite_code_retries):
            try:
                invite_code = generate_invite_code()
                
                new_draw = Draw(
                    creator_id=creator_id,
                    draw_type=DrawType.DYNAMIC.value,
                    status=DrawStatus.ACTIVE.value,
                    require_address=require_address,
                    require_phone=require_phone,
                    draw_date=draw_date,
                    invite_code=invite_code,
                    language=language
                )
                self.db.add(new_draw)
                self.db.flush()
                
                organizer_participant = Participant(
                    draw_id=new_draw.id,
                    first_name=organizer_first_name,
                    last_name=organizer_last_name,
                    email=organizer_email,
                    address=organizer_address,
                    phone=organizer_phone
                )
                self.db.add(organizer_participant)
                self.db.commit()
                self.db.refresh(new_draw)
                
                logger.info(
                    f"Dynamic draw created: draw_id={new_draw.id}, "
                    f"creator_id={creator_id}, invite_code={invite_code}"
                )
                
                return new_draw
                
            except IntegrityError as e:
                self.db.rollback()
                
                if new_draw is not None and new_draw in self.db:
                    self.db.expunge(new_draw)
                if organizer_participant is not None and organizer_participant in self.db:
                    self.db.expunge(organizer_participant)
                new_draw = None
                organizer_participant = None
                
                error_str = str(e).lower()
                orig_error = str(getattr(e, 'orig', '')).lower()
                full_error = f"{error_str} {orig_error}"
                
                is_invite_code_conflict = (
                    'draws_invite_code_key' in full_error or
                    'idx_draws_invite_code' in full_error or
                    ('draws' in full_error and 'invite_code' in full_error)
                )
                
                is_participant_conflict = (
                    'participants_' in full_error and (
                        '_key"' in full_error or
                        '_key\'' in full_error or
                        'pkey' in full_error
                    )
                )
                
                if is_invite_code_conflict:
                    logger.warning(
                        f"Invite code collision detected (attempt {attempt + 1}/{max_invite_code_retries}): "
                        f"retrying..."
                    )
                    continue
                elif is_participant_conflict:
                    logger.error(f"Participant constraint violation: {e}")
                    raise ParticipantConstraintError(
                        "Participant information conflicts with existing records"
                    ) from e
                else:
                    logger.error(f"Database constraint violation: {e}")
                    raise DatabaseConstraintError(
                        "Database operation failed due to constraint violation"
                    ) from e
                    
            except Exception as e:
                self.db.rollback()
                
                if new_draw and new_draw in self.db:
                    self.db.expunge(new_draw)
                if organizer_participant and organizer_participant in self.db:
                    self.db.expunge(organizer_participant)
                
                logger.error(f"Unexpected error creating dynamic draw: {e}")
                raise DrawServiceException(
                    f"Failed to create dynamic draw: {str(e)}"
                ) from e
        
        logger.error(
            f"Failed to generate unique invite code after {max_invite_code_retries} retries"
        )
        raise InviteCodeGenerationError(
            f"Failed to generate unique invite code after {max_invite_code_retries} attempts"
        )
    
    def execute_draw(self, draw_id: int) -> List[DrawResult]:
        """
        Execute the draw and return results
        
        Args:
            draw_id: ID of the draw to execute
            
        Returns:
            List of created DrawResult objects
            
        Raises:
            DrawNotFoundError: If draw is not found
            InsufficientParticipantsError: If less than 3 participants
            DrawAlreadyCompletedError: If draw is already completed
        """
        draw = self._get_draw(draw_id)
        self._validate_draw_status(draw)
        participants = self._get_participants(draw_id)
        self._validate_participant_count(participants, draw_id)
        matches = self._generate_matches(participants)
        draw_results = self._create_draw_results(draw_id, matches)
        self._update_draw_status(draw, DrawStatus.COMPLETED)
        
        logger.info(
            f"Draw executed successfully: draw_id={draw_id}, "
            f"participants={len(participants)}, matches={len(draw_results)}"
        )
        
        return draw_results
    
    def _get_draw(self, draw_id: int) -> Draw:
        draw = self.db.query(Draw).filter(Draw.id == draw_id).first()
        
        if not draw:
            logger.error(f"Draw not found: draw_id={draw_id}")
            raise DrawNotFoundError(f"Draw with id {draw_id} not found")
        
        return draw
    
    def _validate_draw_status(self, draw: Draw) -> None:
        if draw.status == DrawStatus.COMPLETED.value:
            logger.error(f"Draw already completed: draw_id={draw.id}")
            raise DrawAlreadyCompletedError(f"Draw {draw.id} is already completed")
    
    def _get_participants(self, draw_id: int) -> List[Participant]:
        return self.db.query(Participant).filter(Participant.draw_id == draw_id).all()
    
    def _validate_participant_count(self, participants: List[Participant], draw_id: int) -> None:
        if len(participants) < 3:
            logger.error(f"Insufficient participants: draw_id={draw_id}, count={len(participants)}")
            raise InsufficientParticipantsError(
                f"Draw requires at least 3 participants, got {len(participants)}"
            )
    
    def _generate_matches(self, participants: List[Participant]) -> List[Dict[str, int]]:
        """Generate matches using derangement algorithm (no self-assignments)"""
        participant_ids = [p.id for p in participants]
        receivers = self._create_derangement(participant_ids)
        matches = [
            {"giver_id": giver_id, "receiver_id": receiver_id}
            for giver_id, receiver_id in zip(participant_ids, receivers)
        ]
        logger.debug(f"Generated {len(matches)} matches")
        return matches
    
    def _create_derangement(self, items: List[int]) -> List[int]:
        """
        Create a derangement (permutation where no element appears in its original position)
        
        Perfect for Secret Santa matching - ensures nobody is matched with themselves.
        """
        n = len(items)
        
        if n < 2:
            raise DrawServiceException("Cannot create derangement with less than 2 items")
        
        if n == 2:
            return [items[1], items[0]]
        
        for _ in range(self.MAX_DERANGEMENT_ATTEMPTS):
            shuffled = items.copy()
            random.shuffle(shuffled)
            
            if all(shuffled[i] != items[i] for i in range(n)):
                return shuffled
        
        return self._deterministic_derangement(items)
    
    def _deterministic_derangement(self, items: List[int]) -> List[int]:
        """Fallback: cyclic permutation [A,B,C,D] -> [B,C,D,A]"""
        return items[1:] + [items[0]]
    
    def _create_draw_results(self, draw_id: int, matches: List[Dict[str, int]]) -> List[DrawResult]:
        """Create DrawResult records in database"""
        draw_results = []
        
        try:
            for match in matches:
                result = DrawResult(
                    draw_id=draw_id,
                    giver_participant_id=match["giver_id"],
                    receiver_participant_id=match["receiver_id"]
                )
                self.db.add(result)
                draw_results.append(result)
            
            logger.info(f"Created {len(draw_results)} DrawResult records")
            
        except IntegrityError as e:
            logger.error(f"Database integrity error: {e}")
            raise DrawServiceException(
                "Failed to create draw results due to database constraint violation"
            ) from e
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            raise DrawServiceException(f"Failed to create draw results: {str(e)}") from e
        
        return draw_results
    
    def _update_draw_status(self, draw: Draw, status: DrawStatus) -> None:
        draw.status = status.value
        logger.info(f"Draw status updated: draw_id={draw.id}, status={status.value}")
    
    def get_draw_results(self, draw_id: int) -> List[DrawResult]:
        """Get all results for a draw"""
        return self.db.query(DrawResult).filter(DrawResult.draw_id == draw_id).all()
    
    def get_participant_match(self, draw_id: int, participant_id: int) -> Optional[DrawResult]:
        """Get the match for a specific participant"""
        return (
            self.db.query(DrawResult)
            .filter(
                DrawResult.draw_id == draw_id,
                DrawResult.giver_participant_id == participant_id
            )
            .first()
        )

