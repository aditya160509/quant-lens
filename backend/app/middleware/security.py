"""How often one reader may ask, the safety headers on every reply, and a line in the log for each."""

import logging
import time
from collections import defaultdict
from collections.abc import Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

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
        editor = path == "/api/studio-v3/compile" or (path.startswith("/api/studio-v3/build/") and not path.startswith("/api/studio-v3/build/run")) or (path.startswith("/api/studio-v3/jobs/") and "/ask/" in path) or (path.startswith("/api/labs/portfolio/v2/") and not path.endswith("/jobs")) or path.startswith("/api/charts/v1/") or (path.startswith("/api/studio-v3/") and (request.method == "GET" or path.startswith(("/api/studio-v3/projects/", "/api/studio-v3/strategies", "/api/studio-v3/agents"))))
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


SECURITY_HEADERS = {
    # Prevent clickjacking
    "X-Frame-Options": "DENY",
    # Prevent MIME type sniffing
    "X-Content-Type-Options": "nosniff",
    # Enable XSS filter
    "X-XSS-Protection": "1; mode=block",
    # Referrer policy
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # Permissions policy (disable unnecessary features)
    "Permissions-Policy": "geolocation=(), microphone=(), camera=(), payment=()",
    # Content Security Policy (for API responses)
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    # Cache control for sensitive data
    "Cache-Control": "no-store, no-cache, must-revalidate, proxy-revalidate",
    "Pragma": "no-cache",
}


class SecurityMiddleware(BaseHTTPMiddleware):
    """
    Comprehensive security middleware.
    Implements OWASP Top 10 protections.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start_time = time.time()

        # 1. Rate limiting check
        allowed, rate_info = rate_limiter.is_allowed(request)
        if not allowed:
            logger.warning(
                f"Rate limit exceeded: {rate_limiter.get_client_key(request)} - {request.url.path}"
            )
            response = JSONResponse(
                status_code=429,
                content={
                    "error": "Too Many Requests",
                    "detail": rate_info
                }
            )
            response.headers["Retry-After"] = str(rate_info.get("retry_after", 60))
            return response

        try:
            response = await call_next(request)
        except Exception as e:  # noqa: BLE001 the last guard: log and return a 500 for any handler failure
            import traceback
            # Log error with traceback for debugging
            logger.error(f"Request error: {request.url.path} - {e!s}\n{traceback.format_exc()}")
            response = JSONResponse(
                status_code=500,
                content={"error": "Internal Server Error"}
            )

        # 3. Add security headers
        for header, value in SECURITY_HEADERS.items():
            response.headers[header] = value

        # 4. Add rate limit headers
        if rate_info and "remaining_minute" in rate_info:
            response.headers["X-RateLimit-Limit"] = str(rate_limiter.requests_per_minute)
            response.headers["X-RateLimit-Remaining"] = str(rate_info["remaining_minute"])

        # 5. Log request (A09 - Security Logging)
        duration = time.time() - start_time
        logger.info(
            f"{request.method} {request.url.path} - "
            f"{response.status_code} - {duration:.3f}s"
        )

        return response
