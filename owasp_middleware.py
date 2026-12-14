"""
RakshaNet India 3.0 — OWASP API Security Hardening Middleware
Architect: Devansh Shukla
Budget: Rs. 0 (100% Python Stdlib — Thread-Safe & 512MB RAM Friendly)
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, Mapping, Optional, Set, Tuple

# Strict CORS allowlist (never reflect arbitrary origins)
ALLOWED_ORIGINS: Set[str] = {
    "https://devanshshukla938.github.io",
    "https://rakshanet-edge.devanshshukla938.workers.dev",
    "https://rakshanet-8ldu.onrender.com",
}

_LOCAL_DEV_ORIGIN_RE = re.compile(r"^http://(?:localhost|127\.0\.0\.1)(?::\d{2,5})?$")

# OWASP baseline security headers for every HTTP response
BASE_SECURITY_HEADERS: Dict[str, str] = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains; preload",
    "Content-Security-Policy": (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    ),
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
}

# Payload caps (bytes) to protect Render 512MB Free Tier from OOM DoS
DEFAULT_MAX_PAYLOAD_BYTES: int = 64 * 1024       # 64 KB for JSON APIs
WEBHOOK_MAX_PAYLOAD_BYTES: int = 256 * 1024      # 256 KB for WhatsApp/Telegram webhooks
MEDIA_MAX_PAYLOAD_BYTES: int = 5 * 1024 * 1024   # 5 MB for APK/QR/screenshot uploads

# Rate limits per endpoint tier: (max_requests, window_seconds)
RATE_TIERS: Dict[str, Tuple[int, int]] = {
    "ai_check": (15, 60),
    "webhook": (30, 60),
    "public_read": (60, 60),
}

# Pre-filter patterns for obvious SQLi, XSS, and Path Traversal probes
_SQLI_RE = re.compile(
    r"(?i)(?:\bunion\b\s+\bselect\b|'\s*or\s*'1'\s*=\s*'1|;\s*drop\s+table\b|"
    r"\bsleep\s*\(\s*\d+\s*\)|--\s*$)"
)
_XSS_RE = re.compile(
    r"(?i)(?:<\s*script\b|javascript\s*:|on(?:error|load|click|mouseover)\s*=|"
    r"<\s*iframe\b|<\s*svg\b[^>]*onload\s*=)"
)
_TRAVERSAL_RE = re.compile(r"(?i)(?:\.\./|\.\.\\|%2e%2e%2f|%2e%2e/|/etc/passwd|/proc/self)")


def get_client_ip(headers: Mapping[str, str], remote_addr: str = "0.0.0.0") -> str:
    """Extract real client IP safely (Cloudflare -> X-Forwarded-For -> socket peer)."""
    norm = {k.lower(): str(v).strip() for k, v in (headers or {}).items()}
    cf_ip = norm.get("cf-connecting-ip", "")
    if cf_ip and len(cf_ip) <= 64:
        return cf_ip
    xff = norm.get("x-forwarded-for", "")
    if xff:
        first = xff.split(",")[0].strip()
        if first and len(first) <= 64:
            return first
    return str(remote_addr or "0.0.0.0")[:64]


def resolve_cors_origin(origin: Optional[str]) -> Optional[str]:
    """Return origin ONLY if it matches RakshaNet's strict CORS allowlist."""
    val = str(origin or "").strip().rstrip("/")
    if not val:
        return None
    if val in ALLOWED_ORIGINS or _LOCAL_DEV_ORIGIN_RE.match(val):
        return val
    return None


def get_security_headers(
    origin: Optional[str] = None,
    no_store: bool = True,
) -> Dict[str, str]:
    """Return full OWASP HTTP response headers + strict CORS header when origin is allowed."""
    hdrs = dict(BASE_SECURITY_HEADERS)
    if no_store:
        hdrs["Cache-Control"] = "no-store"
    allowed = resolve_cors_origin(origin)
    if allowed:
        hdrs["Access-Control-Allow-Origin"] = allowed
        hdrs["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        hdrs["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-API-Key"
        hdrs["Vary"] = "Origin"
    return hdrs


def apply_security_headers(handler: Any, origin: Optional[str] = None, no_store: bool = True) -> None:
    """Apply OWASP headers onto a Python stdlib BaseHTTPRequestHandler instance."""
    for key, val in get_security_headers(origin=origin, no_store=no_store).items():
        handler.send_header(key, val)


def check_payload_size(
    content_length_header: Optional[str],
    max_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES,
) -> Tuple[bool, int, str]:
    """
    Validate Content-Length before reading request body.
    Returns (allowed, http_status, reason).
    """
    if content_length_header is None or str(content_length_header).strip() == "":
        return True, 200, "ok"
    try:
        length = int(str(content_length_header).strip())
    except ValueError:
        return False, 400, "invalid_content_length"
    if length < 0:
        return False, 400, "negative_content_length"
    if length > max_bytes:
        return False, 413, f"payload_too_large_max_{max_bytes}_bytes"
    return True, 200, "ok"


def classify_rate_tier(path: str) -> str:
    p = str(path or "").lower()
    if p.startswith("/whatsapp") or p.startswith("/telegram"):
        return "webhook"
    if any(p.startswith(x) for x in ("/v1/check", "/api/verify", "/api/takedown", "/api/hygiene", "/api/brand-shield", "/api/scam")):
        return "ai_check"
    return "public_read"


def inspect_request_safety(path: str, query_or_body: str = "") -> Dict[str, Any]:
    """Detect obvious SQLi, XSS, and Path Traversal attack payloads."""
    hits = []
    combined = f"{path or ''} {query_or_body or ''}"
    if _TRAVERSAL_RE.search(path or "") or _TRAVERSAL_RE.search(query_or_body or ""):
        hits.append("path_traversal")
    if _SQLI_RE.search(combined):
        hits.append("sqli_probe")
    if _XSS_RE.search(combined):
        hits.append("xss_probe")
    return {
        "safe": len(hits) == 0,
        "threats": hits,
    }


class SlidingWindowRateLimiter:
    """Memory-bounded, thread-safe per-IP sliding-window rate limiter."""

    def __init__(self, max_tracked_keys: int = 5000) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = {}
        self._max_tracked_keys = max_tracked_keys

    def _evict_if_needed(self, now: float, window: int) -> None:
        if len(self._buckets) < self._max_tracked_keys:
            return
        stale = [k for k, q in self._buckets.items() if not q or (now - q[-1]) > window]
        for k in stale:
            self._buckets.pop(k, None)
        while len(self._buckets) >= self._max_tracked_keys:
            oldest_key = next(iter(self._buckets))
            self._buckets.pop(oldest_key, None)

    def allow(
        self,
        ip: str,
        tier: str = "public_read",
        now: Optional[float] = None,
    ) -> Tuple[bool, int, int]:
        """
        Check whether (ip, tier) is within rate limit.
        Returns (allowed, remaining, retry_after_seconds).
        """
        limit, window = RATE_TIERS.get(tier, RATE_TIERS["public_read"])
        ts = time.monotonic() if now is None else float(now)
        key = f"{tier}:{ip}"
        with self._lock:
            self._evict_if_needed(ts, window)
            q = self._buckets.setdefault(key, deque())
            cutoff = ts - window
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window - (ts - q[0])) + 1)
                return False, 0, retry_after
            q.append(ts)
            return True, max(0, limit - len(q)), 0


# Shared singleton instance for main.py
RATE_LIMITER = SlidingWindowRateLimiter()


def _run_self_tests() -> None:
    # Test 1: Rate limiter allows up to tier limit and blocks excess
    rl = SlidingWindowRateLimiter()
    t0 = 1000.0
    for i in range(15):
        ok, rem, retry = rl.allow("203.0.113.5", tier="ai_check", now=t0 + i * 0.1)
        assert ok is True, f"Request {i} should pass"
    ok, rem, retry = rl.allow("203.0.113.5", tier="ai_check", now=t0 + 2.0)
    assert ok is False and rem == 0 and retry >= 1, (ok, rem, retry)

    # Test 2: Window expiry resets rate limit
    ok_after, _, _ = rl.allow("203.0.113.5", tier="ai_check", now=t0 + 65.0)
    assert ok_after is True, "Rate limit should reset after window"

    # Test 3: Payload size guard blocks > 64KB and invalid lengths
    assert check_payload_size("1024")[0] is True
    ok_big, code_big, _ = check_payload_size(str(100 * 1024))
    assert ok_big is False and code_big == 413
    ok_bad, code_bad, _ = check_payload_size("not-a-number")
    assert ok_bad is False and code_bad == 400

    # Test 4: Strict CORS allowlist allows RakshaNet and rejects evil domain
    assert resolve_cors_origin("https://devanshshukla938.github.io") == "https://devanshshukla938.github.io"
    assert resolve_cors_origin("https://evil-phishing-site.xyz") is None

    # Test 5: OWASP security headers present
    hdrs = get_security_headers(origin="https://devanshshukla938.github.io")
    for h in ("Strict-Transport-Security", "Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options"):
        assert h in hdrs, f"Missing header {h}"

    # Test 6: SQLi, XSS, and Path Traversal detection
    assert inspect_request_safety("/api/cases", "q=1' OR '1'='1")["safe"] is False
    assert inspect_request_safety("/api/cases", "<script>alert(1)</script>")["safe"] is False
    assert inspect_request_safety("/../../etc/passwd")["safe"] is False
    assert inspect_request_safety("/api/cases", "RBI advisory 2026")["safe"] is True

    # Test 7: Client IP extraction prioritizes CF-Connecting-IP
    assert get_client_ip({"CF-Connecting-IP": "198.51.100.7", "X-Forwarded-For": "10.0.0.1"}) == "198.51.100.7"

    print("OWASP_MIDDLEWARE_SELF_TESTS_7_OF_7_PASSED")


if __name__ == "__main__":
    _run_self_tests()
