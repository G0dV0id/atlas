"""
API key authentication middleware and dependency for Atlas.

Design rationale:
For single-user local development, authentication is disabled by default
when ATLAS_API_KEYS is not configured. When deployed to a shared server or
production environment, setting ATLAS_API_KEYS to a comma-separated list
of authorized secret tokens enforces Bearer token authentication on all
endpoints except public health probes.

Exempt routes:
- /health, /health/live, /health/ready, /docs, /openapi.json, /redoc
"""

import logging

from fastapi import Header, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings
from app.errors import AtlasError

logger = logging.getLogger("atlas.auth")


security_scheme = HTTPBearer(auto_error=False)

EXEMPT_PATH_PREFIXES = (
    "/health",
    "/docs",
    "/openapi.json",
    "/redoc",
)


class UnauthorizedError(AtlasError):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "unauthorized"

    def __init__(self, message: str = "Invalid or missing API key"):
        super().__init__(message)


def get_configured_api_keys() -> set[str]:
    """Parses ATLAS_API_KEYS from config into a clean set of valid tokens."""
    raw_keys = settings.atlas_api_keys if hasattr(settings, "atlas_api_keys") else ""
    if not raw_keys:
        return set()
    return {k.strip() for k in str(raw_keys).split(",") if k.strip()}


def require_api_key(
    request: Request,
    auth_header: HTTPAuthorizationCredentials | None = Security(security_scheme),
    x_api_key: str | None = Header(None, alias="X-API-Key"),
) -> str | None:
    """
    FastAPI dependency that validates incoming requests against configured API keys.
    If no keys are configured in the environment, authentication is bypassed.
    """
    configured_keys = get_configured_api_keys()
    if not configured_keys:
        return None  # Auth is disabled

    # Check for path exemptions
    path = request.url.path
    if any(path.startswith(prefix) for prefix in EXEMPT_PATH_PREFIXES):
        return None

    # Check Bearer token or X-API-Key header
    token = None
    if auth_header and auth_header.credentials:
        token = auth_header.credentials.strip()
    elif x_api_key:
        token = x_api_key.strip()

    if not token or token not in configured_keys:
        logger.warning(f"Unauthorized request to {path} from {request.client.host if request.client else 'unknown'}")
        raise UnauthorizedError("Missing or invalid authorization token")

    return token
