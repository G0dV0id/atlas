from starlette.middleware.base import BaseHTTPMiddleware
import uuid
import contextvars
from fastapi.responses import JSONResponse

request_id_var = contextvars.ContextVar("request_id")

class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request_id = str(uuid.uuid4())
        request_id_var.set(request_id)
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
