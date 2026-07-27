from typing import Any

class AtlasError(Exception):
    """Base error class for Atlas API errors."""
    def __init__(self, status_code: int, error_code: str, message: str):
        self.status_code = status_code
        self.error_code = error_code
        self.message = message

class NotFoundError(AtlasError):
    """Raised when a requested resource is not found."""
    def __init__(self, message: str = "Resource not found"):
        super().__init__(404, "ERR_NOT_FOUND", message)

class StateConflictError(AtlasError):
    """Raised when an operation conflicts with the current state."""
    def __init__(self, message: str = "Operation conflicts with current state"):
        super().__init__(409, "ERR_STATE_CONFLICT", message)

class InvalidGitHubURLError(AtlasError):
    """Raised for invalid GitHub repository URLs."""
    def __init__(self, message: str = "Invalid GitHub URL provided"):
        super().__init__(400, "ERR_INVALID_GITHUB_URL", message)

class EmbeddingProviderError(AtlasError):
    """Raised when there's an error with the embedding service."""
    def __init__(self, message: str = "Embedding service unavailable"):
        super().__init__(503, "ERR_EMBEDDING_SERVICE", message)

class GenerationProviderError(AtlasError):
    """Raised when there's an error with the generation service."""
    def __init__(self, message: str = "Generation service unavailable"):
        super().__init__(503, "ERR_GENERATION_SERVICE", message)

class PipelineStateError(AtlasError):
    """Raised when an operation is attempted in an invalid state."""
    def __init__(self, message: str = "Invalid pipeline state transition"):
        super().__init__(422, "ERR_PIPELINE_STATE", message)
