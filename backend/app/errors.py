class AtlasError(Exception):
    """
    Base exception for all Atlas API errors.
    Allows standardizing the error response structure across the application.
    """
    def __init__(self, message: str, status_code: int, error_code: str):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


class NotFoundError(AtlasError):
    def __init__(self, message: str, error_code: str = "NOT_FOUND"):
        super().__init__(message, status_code=404, error_code=error_code)


class StateConflictError(AtlasError):
    def __init__(self, message: str, error_code: str = "STATE_CONFLICT"):
        super().__init__(message, status_code=409, error_code=error_code)
