"""
RakshaNet India 3.0 — Phase 4 (Step 30): B2B Threat Intelligence API Gateway
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Sustainability Model: 100% FREE Forever for Indian Citizens | Optional B2B API Tiers for Startups & Fintechs

Security Features (OWASP API Top 10 Compliant):
  - API keys stored strictly as SHA-256 hashes (never plaintext)
  - Constant-time key comparison (hmac.compare_digest)
  - Per-key sliding-window rate limiting (HTTP 429)
  - Automatic DPDP PII scrubbing before logging/returning results
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import deque
from datetime import datetime, timezone, timedelta
from typing import Any, Deque, Dict, Optional, Tuple

import owasp_lite_scanner
import pii_hygiene
import qr_ocr_shield
import scam_shield

IST = timezone(timedelta(hours=5, minutes=30))

TIER_LIMITS_PER_MIN: Dict[str, int] = {
    "COMMUNITY_FREE": 60,
    "STARTUP_B2B": 600,
    "ENTERPRISE_FINTECH": 3000,
}


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def _hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class APIKeyRegistry:
    """In-memory SHA-256 hashed B2B API key store with per-key sliding-window rate limiter."""

    def __init__(self) -> None:
        self._keys: Dict[str, Dict[str, Any]] = {}
        self._windows: Dict[str, Deque[float]] = {}

    def issue_key(self, org_name: str, tier: str = "STARTUP_B2B", custom_rpm: Optional[int] = None) -> Dict[str, Any]:
        """Generate a new prefixed B2B key, store ONLY its SHA-256 hash, and return plaintext once."""
        norm_tier = tier.upper().strip()
        if norm_tier not in TIER_LIMITS_PER_MIN:
            norm_tier = "COMMUNITY_FREE"
        rpm = int(custom_rpm) if custom_rpm is not None else TIER_LIMITS_PER_MIN[norm_tier]

        raw_key = f"rn_b2b_{secrets.token_urlsafe(24)}"
        key_hash = _hash_api_key(raw_key)
        self._keys[key_hash] = {
            "org_name": (org_name or "Unknown Org").strip()[:80],
            "tier": norm_tier,
            "rpm_limit": max(1, rpm),
            "active": True,
            "total_requests": 0,
            "created_at_ist": now_ist_str(),
        }
        self._windows[key_hash] = deque()
        return {
            "api_key": raw_key,
            "key_hash_prefix": key_hash[:12],
            "org_name": self._keys[key_hash]["org_name"],
            "tier": norm_tier,
            "rpm_limit": self._keys[key_hash]["rpm_limit"],
        }

    def revoke_key(self, raw_key: str) -> bool:
        key_hash = _hash_api_key(raw_key or "")
        if key_hash in self._keys:
            self._keys[key_hash]["active"] = False
            return True
        return False

    def authenticate_and_limit(self, raw_key: str, now: Optional[float] = None) -> Tuple[int, Dict[str, Any]]:
        """Validate API key in constant time and enforce 60-second sliding-window rate limit."""
        if not raw_key or not raw_key.startswith("rn_b2b_"):
            return 401, {"ok": False, "error": "Missing or invalid X-RakshaNet-API-Key"}

        candidate_hash = _hash_api_key(raw_key)
        matched_hash: Optional[str] = None
        for stored_hash in self._keys:
            if hmac.compare_digest(stored_hash, candidate_hash):
                matched_hash = stored_hash
                break

        if not matched_hash or not self._keys[matched_hash]["active"]:
            return 401, {"ok": False, "error": "Invalid or revoked API key"}

        meta = self._keys[matched_hash]
        ts = time.time() if now is None else float(now)
        win = self._windows[matched_hash]
        while win and (ts - win[0]) >= 60.0:
            win.popleft()

        if len(win) >= meta["rpm_limit"]:
            return 429, {
                "ok": False,
                "error": "Rate limit exceeded",
                "tier": meta["tier"],
                "rpm_limit": meta["rpm_limit"],
                "remaining": 0,
            }

        win.append(ts)
        meta["total_requests"] += 1
        return 200, {
            "ok": True,
            "org_name": meta["org_name"],
            "tier": meta["tier"],
            "rpm_limit": meta["rpm_limit"],
            "remaining": max(0, meta["rpm_limit"] - len(win)),
        }


def handle_b2b_request(
    endpoint: str,
    api_key: str,
    payload: Dict[str, Any],
    registry: APIKeyRegistry,
    now: Optional[float] = None,
) -> Tuple[int, Dict[str, Any]]:
    """Unified authenticated B2B Threat Intelligence request handler."""
    status, auth = registry.authenticate_and_limit(api_key, now=now)
    if status != 200:
        return status, auth

    ep = (endpoint or "").strip().lower()
    body = payload if isinstance(payload, dict) else {}

    if ep == "/v1/b2b/scam-check":
        text = str(body.get("text") or "").strip()
        if not text:
            return 400, {"ok": False, "error": "Missing 'text' field"}
        scrubbed = pii_hygiene.scrub_indian_pii(text)
        result = scam_shield.analyze_scam_message(scrubbed["sanitized_text"], language=str(body.get("lang") or "en"))
        return 200, {
            "ok": True,
            "endpoint": ep,
            "pii_redacted": scrubbed["pii_detected"],
            "rate_limit_remaining": auth["remaining"],
            "result": result,
        }

    if ep == "/v1/b2b/upi-qr-check":
        uri = str(body.get("uri") or "").strip()
        if not uri:
            return 400, {"ok": False, "error": "Missing 'uri' field"}
        result = qr_ocr_shield.analyze_upi_uri(uri)
        return 200, {
            "ok": True,
            "endpoint": ep,
            "rate_limit_remaining": auth["remaining"],
            "result": result,
        }

    if ep == "/v1/b2b/owasp-headers":
        target_url = str(body.get("url") or "").strip()
        headers = body.get("headers") if isinstance(body.get("headers"), dict) else {}
        if not target_url:
            return 400, {"ok": False, "error": "Missing 'url' field"}
        result = owasp_lite_scanner.audit_response_headers(target_url, headers)
        return 200, {
            "ok": True,
            "endpoint": ep,
            "rate_limit_remaining": auth["remaining"],
            "result": result,
        }

    return 404, {"ok": False, "error": f"Unknown B2B endpoint: {endpoint}"}


def _run_self_tests() -> None:
    reg = APIKeyRegistry()

    # Test 1: Issue key — plaintext never stored in registry dict keys/values
    issued = reg.issue_key("BharatPay FinTech", tier="STARTUP_B2B", custom_rpm=3)
    raw_key = issued["api_key"]
    assert raw_key.startswith("rn_b2b_") and raw_key not in reg._keys, issued

    # Test 2: Unauthorized request rejected with 401
    s_unauth, _ = handle_b2b_request("/v1/b2b/scam-check", "wrong_key", {"text": "hi"}, reg, now=100.0)
    assert s_unauth == 401, s_unauth

    # Test 3: /v1/b2b/scam-check catches Digital Arrest + scrubs Aadhaar PII
    s1, r1 = handle_b2b_request(
        "/v1/b2b/scam-check",
        raw_key,
        {"text": "CBI Mumbai Police Digital Arrest! Transfer Rs 50000 to RBI verification account. Aadhaar 2345 6789 0123"},
        reg,
        now=100.0,
    )
    assert s1 == 200 and r1["pii_redacted"] is True and r1["result"]["verdict"] == "SCAM", r1

    # Test 4: /v1/b2b/upi-qr-check catches fake Cashback QR
    s2, r2 = handle_b2b_request(
        "/v1/b2b/upi-qr-check",
        raw_key,
        {"uri": "upi://pay?pa=scam@ybl&pn=PhonePe%20Cashback&am=9999&tn=Receive%20Cashback"},
        reg,
        now=101.0,
    )
    assert s2 == 200 and r2["result"]["verdict"] == "SCAM_QR", r2

    # Test 5: Per-key rate limiter triggers 429 on 4th request within 60s (limit=3)
    s3, _ = handle_b2b_request("/v1/b2b/owasp-headers", raw_key, {"url": "https://example.org/", "headers": {}}, reg, now=102.0)
    s4, r4 = handle_b2b_request("/v1/b2b/scam-check", raw_key, {"text": "hello"}, reg, now=103.0)
    assert s3 == 200 and s4 == 429 and r4["remaining"] == 0, (s3, s4, r4)

    # Test 6: Revoked key rejected immediately with 401
    assert reg.revoke_key(raw_key) is True
    s_rev, _ = handle_b2b_request("/v1/b2b/scam-check", raw_key, {"text": "hello"}, reg, now=200.0)
    assert s_rev == 401, s_rev

    print("B2B_API_SELF_TESTS_6_OF_6_PASSED")


if __name__ == "__main__":
    _run_self_tests()
