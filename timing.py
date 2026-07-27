from starlette.middleware.base import BaseHTTPMiddleware
import time
from fastapi.responses import JSONResponse

class TimingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        start_time = time.perf_counter()
        response = await call_next(request)
        duration_ms = int((time.perf_counter() - start_time) * 1000)
        response.headers["X-Response-Time-Ms"] = str(duration_ms)
        return response
