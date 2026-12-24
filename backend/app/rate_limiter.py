import time
from collections import defaultdict

from fastapi import HTTPException, Request, status


class RateLimiter:
    def __init__(self, calls: int, window: int):
        self.calls = calls
        self.window = window
        # maps IP to list of timestamps
        self.history: dict[str, list[float]] = defaultdict(list)

    def __call__(self, request: Request):
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            client_ip = forwarded_for.split(",")[0].strip()
        else:
            client_ip = request.client.host if request.client else "unknown"
        now = time.time()

        # Clean up old timestamps
        self.history[client_ip] = [ts for ts in self.history[client_ip] if now - ts < self.window]

        if len(self.history[client_ip]) >= self.calls:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Rate limit exceeded. Please try again later.")

        self.history[client_ip].append(now)


# Basic instance for expensive endpoints: 10 requests per minute
query_rate_limiter = RateLimiter(calls=10, window=60)
