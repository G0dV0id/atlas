"""
Error classes for the Atlas API, used by the global FastAPI exception handler to return structured JSON responses instead of raw HTTPException instances.
"""

from typing import Any

class AtlasError(Exception):
    """Base error class for Atlas API errors."""
    status_code: int = 400
    error_code: str = "generic_error"

    def __init__(self, message: str) -> None:
        self.message = message


class NotFoundError(AtlasError):
    """Raised when a requested resource is not found."""
    status_code = 404
    error_code = "not_found"


class StateConflictError(AtlasError):
    """Raised when an operation conflicts with the current state."""
    status_code = 409
    error_code = "state_conflict"
