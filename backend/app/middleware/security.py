"""How often one reader may ask, the safety headers on every reply, and a line in the log for each."""

import logging
import time
from collections import defaultdict

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

class RateLimiter:
    """
    Token bucket rate limiter with sliding window.
    Scales to 10,000+ users with O(1) operations.
    """

    def __init__(
        self,
        requests_per_minute: int = 60,
        requests_per_hour: int = 1000,
        burst_limit: int = 10,
        cleanup_interval: int = 300  # 5 minutes
    ):
        self.requests_per_minute = requests_per_minute
        self.requests_per_hour = requests_per_hour
        self.burst_limit = burst_limit
        self.cleanup_interval = cleanup_interval

        # In-memory storage (use Redis for multi-instance production)
        self._minute_buckets: dict[str, list[float]] = defaultdict(list)
        self._hour_buckets: dict[str, list[float]] = defaultdict(list)
        self._blocked_ips: dict[str, float] = {}
        self._last_cleanup = time.time()

    def _cleanup(self):
        """Remove stale entries to prevent memory bloat"""
        now = time.time()
        if now - self._last_cleanup < self.cleanup_interval:
            return

        cutoff_minute = now - 60
        cutoff_hour = now - 3600

        # Clean minute buckets
        for key in list(self._minute_buckets.keys()):
            self._minute_buckets[key] = [
                t for t in self._minute_buckets[key] if t > cutoff_minute
            ]
            if not self._minute_buckets[key]:
                del self._minute_buckets[key]

        # Clean hour buckets
        for key in list(self._hour_buckets.keys()):
            self._hour_buckets[key] = [
                t for t in self._hour_buckets[key] if t > cutoff_hour
            ]
            if not self._hour_buckets[key]:
                del self._hour_buckets[key]

        # Clean expired blocks
        for ip in list(self._blocked_ips.keys()):
            if self._blocked_ips[ip] < now:
                del self._blocked_ips[ip]

        self._last_cleanup = now

    def get_client_key(self, request: Request) -> str:
        """Extract client identifier (IP or user ID)"""
        # Try to get real IP from proxy headers
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            ip = forwarded.split(",")[0].strip()
        else:
            ip = request.client.host if request.client else "unknown"

        # Include user ID if authenticated for per-user limits
        user_id = getattr(request.state, "user_id", None)
        if user_id:
            return f"user:{user_id}"

        return f"ip:{ip}"

    def is_allowed(self, request: Request) -> tuple[bool, dict | None]:
        """
        Check if request is allowed.
        Returns (allowed, rate_limit_info)
        """
        if request.method == "OPTIONS":  # a browser's own CORS preflight: never counted, or an allowed call fails as "Failed to fetch"
            return True, {}
        self._cleanup()
        now = time.time()
        key = self.get_client_key(request)
        # Build's editor calls (lint, types, hover, lenses, outline) fire on every pause in typing; give them their own,
        # larger bucket so editing never locks the rest of the app out. So do the questions a page of cards asks of a finished
        # run, one per card, the saved portfolios behind every page, the chart page, where every chart of a grid asks for its own bars, and reading, saving and committing in Studio. Runs stay in the normal bucket.
        path = request.url.path
        editor = path == "/api/studio-v3/compile" or (path.startswith("/api/studio-v3/build/") and not path.startswith("/api/studio-v3/build/run")) or (path.startswith("/api/studio-v3/jobs/") and "/ask/" in path) or (path.startswith("/api/labs/portfolio/v2/") and not path.endswith("/jobs")) or path.startswith("/api/labs/research/") or path.startswith("/api/charts/v1/") or (path.startswith("/api/studio-v3/") and (request.method == "GET" or path.startswith(("/api/studio-v3/projects/", "/api/studio-v3/strategies", "/api/studio-v3/agents"))))
        scale = 5 if editor else 1
        if editor:
            key += ":editor"

        # Check if blocked
        if key in self._blocked_ips:
            if self._blocked_ips[key] > now:
                return False, {
                    "blocked_until": self._blocked_ips[key],
                    "reason": "Too many requests"
                }
            del self._blocked_ips[key]

        # Check minute limit
        minute_requests = [t for t in self._minute_buckets[key] if t > now - 60]
        if len(minute_requests) >= self.requests_per_minute * scale:
            # Temp block for escalating violations
            self._blocked_ips[key] = now + 60  # Block for 1 minute
            return False, {
                "limit": self.requests_per_minute,
                "window": "minute",
                "retry_after": 60
            }

        # Check hour limit
        hour_requests = [t for t in self._hour_buckets[key] if t > now - 3600]
        if len(hour_requests) >= self.requests_per_hour * scale:
            self._blocked_ips[key] = now + 300  # Block for 5 minutes
            return False, {
                "limit": self.requests_per_hour,
                "window": "hour",
                "retry_after": 300
            }

        # Check burst (10 requests in 1 second)
        recent = [t for t in minute_requests if t > now - 1]
        if len(recent) >= self.burst_limit * scale:
            return False, {
                "limit": self.burst_limit,
                "window": "burst",
                "retry_after": 1
            }

        # Allow and record
        self._minute_buckets[key].append(now)
        self._hour_buckets[key].append(now)

        return True, {
            "remaining_minute": self.requests_per_minute - len(minute_requests) - 1,
            "remaining_hour": self.requests_per_hour - len(hour_requests) - 1
        }

# Global rate limiter instance
rate_limiter = RateLimiter(
    requests_per_minute=120,  # 2 req/sec steady
    requests_per_hour=3000,   # 50 req/min average
    burst_limit=20            # Allow short bursts
)


# A page of this API can be framed, sniffed or kept by nobody.
HEADERS = tuple((k.lower().encode(), v.encode()) for k, v in {
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "X-XSS-Protection": "1; mode=block",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=(), payment=()",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store, no-cache, must-revalidate, proxy-revalidate",
    "Pragma": "no-cache",
}.items())
_SET = frozenset(k for k, _ in HEADERS)


class SecurityMiddleware:
    """Asks the limiter, adds the headers and writes the line. It passes messages on as they come, so a stream is never held."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        began, request = time.perf_counter(), Request(scope)
        allowed, info = rate_limiter.is_allowed(request)
        if not allowed:
            logger.warning("Rate limit exceeded: %s - %s", rate_limiter.get_client_key(request), scope["path"])
            await JSONResponse({"error": "Too Many Requests", "detail": info}, 429, {"Retry-After": str(info.get("retry_after", 60))})(scope, receive, send)
            return
        extra = [*HEADERS]
        if info and "remaining_minute" in info:
            extra += [(b"x-ratelimit-limit", str(rate_limiter.requests_per_minute).encode()), (b"x-ratelimit-remaining", str(info["remaining_minute"]).encode())]
        status = 0

        async def sent(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [(k, v) for k, v in message.get("headers", ()) if k.lower() not in _SET] + extra
            await send(message)

        try:
            await self.app(scope, receive, sent)
        except Exception:
            logger.exception("Request error: %s", scope["path"])
            if status:  # the reply is on its way: nothing better can be said
                raise
            await JSONResponse({"error": "Internal Server Error"}, 500)(scope, receive, sent)
        logger.info("%s %s - %s - %.3fs", scope["method"], scope["path"], status, time.perf_counter() - began)
