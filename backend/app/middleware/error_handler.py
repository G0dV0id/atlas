import logging

from fastapi import Request
from fastapi.responses import JSONResponse

from app.errors import AtlasError

logger = logging.getLogger("atlas.middleware.error_handler")


async def atlas_error_handler(request: Request, exc: AtlasError) -> JSONResponse:
    logger.error(f"AtlasError caught: {exc.error_code} - {exc.message}")
    return JSONResponse(
        status_code=exc.status_code,
        content={"error_code": exc.error_code, "message": exc.message},
    )
