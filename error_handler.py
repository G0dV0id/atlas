from fastapi.responses import JSONResponse
from app.errors import AtlasError

async def atlas_error_handler(request, exc):
    if isinstance(exc, AtlasError):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.error_code,
                "message": exc.message
            }
        )
    return JSONResponse(
        status_code=500,
        content={"error_code": "internal_error", "message": "Unexpected error"}
    )
