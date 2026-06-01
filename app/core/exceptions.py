class DrawServiceException(Exception):
    """Base exception for draw service operations"""
    pass


class InsufficientParticipantsError(DrawServiceException):
    """Raised when a draw has insufficient participants"""
    pass


class DrawAlreadyCompletedError(DrawServiceException):
    """Raised when attempting to execute an already completed draw"""
    pass


class DrawNotFoundError(DrawServiceException):
    """Raised when a draw is not found"""
    pass


class InviteCodeGenerationError(DrawServiceException):
    """Raised when failed to generate a unique invite code after multiple retries"""
    pass


class ParticipantConstraintError(DrawServiceException):
    """Raised when a participant constraint is violated (e.g. duplicate email in same draw)"""
    
    def __init__(self, message: str = "Participant constraint violation"):
        self.message = message
        super().__init__(self.message)


class DatabaseConstraintError(DrawServiceException):
    """Raised when an unknown database constraint is violated"""
    
    def __init__(self, message: str = "Database constraint violation"):
        self.message = message
        super().__init__(self.message)

