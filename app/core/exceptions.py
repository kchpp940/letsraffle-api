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


class DuplicateEmailError(DrawServiceException):
    """Raised when duplicate emails are found in participants"""
    def __init__(self, email: str):
        self.email = email
        super().__init__(f"Duplicate email found: {email}")

